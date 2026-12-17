"""Report the locked example pilot and run a gated independent-seed replication.

validate and report never call the model. run requires a passed pilot gate
and completed independent native baseline. All training uses the unmodified
prelocked fit procedure, which is checked by SHA256 before replication.
"""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
from itertools import product
import math
from pathlib import Path
from statistics import fmean

import assess
from report import count_row,table
import replicate_hybrid as base
import example_skill as e

ROOT=e.ROOT
OUT=ROOT/'example-replication'
METHODS=('Example','SkillOpt')
CALL='fair-replica-example'


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def verify_protocol():
    proto=e.rd(e.OUT/'protocol.json')
    if proto['script_sha256']!=sha(Path(e.__file__)) or assess.digest(e.PLAN)!=assess.digest(
           {k:proto[k] for k in e.PLAN}):
        raise ValueError('Original prelocked example method differs from source.')
    return proto


def gate():
    proto=verify_protocol()
    p=e.OUT/'results.json'
    if not p.is_file():return dict(status='pending',reason='pilot results incomplete')
    frozen=e.rd(e.OUT/'frozen.json')
    panel=e.rd(e.OUT/'instances.json')
    if frozen['plan']!=proto or assess.digest(panel)!=proto['panel_hash']:raise ValueError('Pilot freeze changed')
    r=e.rd(p);scores=r['methods']
    for m,s in product(METHODS,e.SEEDS):
        rows=scores[m][str(s)]['draws']
        if {(d['slot'],d['rep']) for d in rows}!=set(product(range(3),(1,2))) or len(rows)!=6:raise ValueError('Incomplete pilot')
        if any(len(row['values'])!=36 or not all(map(math.isfinite,row['values'])) for row in rows):raise ValueError('Bad case scores')
        v=[[fmean(x) for x in zip(*(row['values'] for row in rows if row['slot']==j),strict=True)] for j in range(3)]
        if not math.isclose(fmean(map(max,zip(*v,strict=True))),scores[m][str(s)]['oracle'],abs_tol=1e-10):raise ValueError('Pilot arithmetic')
    d=[scores['Example'][str(s)]['oracle']-scores['SkillOpt'][str(s)]['oracle'] for s in e.SEEDS]
    decision=fmean(d)>=proto['threshold'] and sum(v>0 for v in d)>=proto['required_seed_wins']
    if not math.isclose(fmean(d),r['mean_delta'],abs_tol=1e-10) or decision!=r['promote'] or d!=r['deltas']:raise ValueError('Gate mismatch')
    return dict(status='pass' if decision else 'fail',deltas=d,mean_delta=fmean(d),source_sha256=sha(p))


def compute_budget(seeds,owners):
    use=defaultdict(Counter)
    namespace_counts=defaultdict(Counter)
    for ln in (ROOT/'usage.jsonl').read_text().splitlines():
        import json
        row=json.loads(ln)
        parts=Path(row['path']).parts
        if len(parts)<4 or parts[2] not in {str(s) for s in seeds}:continue
        ns=parts[1]
        if ns=='fair-common' or ns=='fair-skillopt':
            count_row(use['Native train'],row)
            stage='initial' if ns=='fair-common' else parts[5] if parts[4]=='optimizer' else parts[4]
            if stage not in set(e.STAGES+['fast-7','fast-8','slow-4']):raise ValueError('Unclassified stage: '+str(parts))
            count_row(namespace_counts[stage],row)
            if stage in e.STAGES:
                count_row(use['Native prefix'],row)
                count_row(use['Example train'],row)
        if ns in ('fair-example-edit','fair-example-cold'):
            count_row(use['Example train'],row)
            count_row(use['Incremental train'],row)
            count_row(use['Example writer' if row['kind']=='operator' else
                          'Edited initial searches' if ns=='fair-example-edit' else 'Paired cold searches'],row)
        if '/inner/' in str(row['path']):
            tag='/'.join(parts[1:-3])
            for m in owners.get(tag,()):
                count_row(use[m+' readout'],row)
            if tag in owners:count_row(use['Physical readout union'],row)
            if ns==CALL:count_row(use['Incremental readout beyond existing native'],row)
    return dict(by_category=use,prefix_and_later_native_stage_totals=namespace_counts)


def owned_tags(docs,seeds,reps,default_call,against=None):
    own=defaultdict(set)
    for m,s,j,r in product(METHODS,seeds,range(3),range(1,reps+1)):
        txt=docs[m][str(s)][j]
        if against is None:ns=default_call
        else:ns=against if m=='SkillOpt' or docs['SkillOpt'][str(s)][j]==txt else default_call
        tag=f'{ns}/{s}/{j}/{r}/{assess.digest(txt)[:24]}'
        own[tag].add(m)
    return own


def cost_table(use):
    return table(['归属','改 skill 调用','写 heuristic 调用','输入 tokens','输出 tokens'],[
        [label,v['operator'],v['heuristic'],f"{v['input']:,}",f"{v['output']:,}"] for label,v in [
         ('SkillOpt 完整训练',use['Native train']),('Example 完整训练（含复用）',use['Example train']),
         ('其中：复用原版前 27 个位置',use['Native prefix']),('其中：Example 新增训练',use['Incremental train']),
         ('SkillOpt 最终读出',use['SkillOpt readout']),('Example 最终读出',use['Example readout']),
         ('两方读出去重后',use['Physical readout union'])]])


def pilot_report():
    status=gate()
    if status['status']=='pending':return status
    result=e.rd(e.OUT/'results.json')
    docs=e.rd(e.OUT/'frozen.json')['docs']
    owners=owned_tags(docs,e.SEEDS,2,'fair-example-dev-draw')
    budget=compute_budget(e.SEEDS,owners)
    if any(budget['by_category'][m+' readout']['heuristic']!=108 for m in METHODS):
        raise ValueError('Each pilot method must be attributed 108 readout calls.')
    e.write_json(e.OUT/'budget.json',budget)
    finals=[e.rd(e.OUT/f'seed-{s}'/'final.json') for s in e.SEEDS]
    seed_rows=[[s,*[f"{result['methods'][m][str(s)]['oracle']:.2f}" for m in METHODS],
                f"{delta:+.2f}",sum(rec['choice'])] for s,delta,rec in zip(e.SEEDS,status['deltas'],finals,strict=True)]
    fidelity=[]
    matched=[[],[]]
    for i in range(2):
        same=valid=hit=n=0
        for rec in finals:
            for slot in rec['fidelity']:
                d=slot[i];k,total=d['program_agreement'];same+=k;valid+=total
                hit+=int(d['example_match'] is True);n+=int(d['example_match'] is not None)
                matched[i].append(d['avg_cold']-d['avg_train'])
        fidelity.append([('原文字','加入例子')[i],f'{same}/{valid}',f'{hit}/{n}',f'{fmean(matched[i]):+.2f}'])
    d=status['mean_delta'];wins=sum(v>0 for v in status['deltas']);passed=status['status']=='pass'
    lines=['# 写入训练中观察到的决策例子，能否提高 skill 分数？','',
        f"这次 development pilot 的平均差是 **{d:+.2f} 分**（Example 减完整 SkillOpt），三个 seeds 赢了 {wins} 个。预先规定至少高 0.5 分且赢两个 seed。"+('达到了复验门槛。' if passed else '没有达到复验门槛。'),
        '', '两方各有 36 个训练位置。Example 复用 SkillOpt 每条链的前 9 个位置，共 27 个；接着分别给三份 skill 加入一个来自实际设计决策的伪代码例子，用 3 个位置评估修改稿；剩下 6 个位置让原文和修改稿各自再生成一次 heuristic。每个位置都用同一 evaluator，对三种问题各写两稿。最后在八种原文/修改稿组合中用 selection 数据选出三份。原版 SkillOpt 用满自己的 36 个位置。','',
        table(['训练 seed','Example','SkillOpt','分差','保留例子的份数 / 3'],seed_rows),'',
        '双方冻结后，在相同的 36 个新 development instances 上测试，每个问题 12 个。每份 skill 在每种问题上独立生成两次 heuristic。先对这两次在同一 instance 上的分数取平均，再从三份 skill 中选得分最高的一份。','',
        '下面单独问一次：重新写出的程序，在同一决策状态下是否会复制原训练程序的选择？统计范围是各份例子所对应问题的 design 实例。两程序都返回有效动作才纳入分母。同一动作也可能由不同理由产生，因此这个数只能衡量行为相似度。','',
        table(['文字','与前缀训练程序做同一选择','在所举例子上选同一动作','重新生成后相对各自首份代码的 selection 分差'],fidelity),'',
        cost_table(budget['by_category']), '','复用的前缀按实际日志计入独立运行 Example 的完整成本。归属包括初始 3 个位置、fast 1–6、slow 2–3 以及这些阶段的反思、合并、排序和 meta 调用。各阶段的实付输入和输出 tokens 见 budget.json。两方法的读出共用相同采样设置，同一位置且文字完全相同的调用可以复用。']
    (e.OUT/'pilot-report-zh.md').write_text('\n'.join(lines)+'\n')
    return status


def replication_plan():
    original=verify_protocol()
    p=e.rd(base.OUT/'protocol.json')
    plan=dict(method_sha256=original['script_sha256'],pilot_protocol=assess.digest(original),
              pilot_gate='delta >= 0.5; at least two strict wins of three',
              training_seeds=base.SEEDS,panel_salt=base.SALT,panel_hash=p['panel_digest'],independent_readouts=3,
              fixed_native_comparator='unaltered full native results for exact locked cases, slots, draws; equal inherited training plus own prefix accounting',
              per_seed_budget=[27,3,6],new_tags=CALL)
    e.immutable(OUT/'protocol.json',plan)
    return plan


def replicate(h,plan,workers=3):
    b=base.CONF
    if not (b/'results.json').exists():
        raise RuntimeError('Independent native comparator incomplete; run or finish the existing replication driver before this optional stage.')
    with ThreadPoolExecutor(workers) as pool:
        finals=list(pool.map(lambda s:e.fit(s,h,dest=OUT),base.SEEDS))
    old=e.rd(b/'frozen.json');raw=e.rd(b/'scores.json');panel=e.rd(b/'instances.json')
    if assess.digest([old['plan'],old['docs']])!=old['signature'] or raw['signature']!=old['signature'] or assess.digest(panel)!=plan['panel_hash'] or raw['panel_hash']!=plan['panel_hash']:
        raise ValueError('Independent comparison provenance mismatch.')
    docs={'Example':{str(s):[d['skill'] for d in rec['docs']] for s,rec in zip(base.SEEDS,finals,strict=True)},
          'SkillOpt':old['docs']['SkillOpt']}
    frozen=dict(plan=plan,docs=docs,baseline_signature=raw['signature'])
    e.immutable(OUT/'frozen.json',frozen)
    owners=owned_tags(docs,base.SEEDS,3,CALL,base.CALL)
    control=raw['results']['SkillOpt']
    ix={(int(s),r['slot'],r['rep']):r for s,rows in control.items() for r in rows}
    keys=list(product(base.SEEDS,range(3),(1,2,3)))
    if set(keys)!=set(ix):raise ValueError('Incomplete comparator rows.')
    def one(k):
        s,j,r=k;oldrow=ix[k];a=docs['Example'][str(s)][j];btxt=docs['SkillOpt'][str(s)][j]
        expected=f'{base.CALL}/{s}/{j}/{r}/{assess.digest(btxt)[:24]}'
        if oldrow['tag']!=expected or oldrow['skill_sha']!=assess.digest(btxt):raise ValueError('Comparator text mismatch.')
        if a==btxt:return {**oldrow,'method':'Example','reused_native':True}
        tag=f'{CALL}/{s}/{j}/{r}/{assess.digest(a)[:24]}'
        rec=h.evaluate(tag,a,mode='sequential')
        if rec['skill']!=a or rec['tag']!=tag:raise ValueError('New draw mismatch.')
        return dict(method='Example',seed=s,slot=j,rep=r,tag=tag,skill_sha=assess.digest(a),sources=rec['sources'],reused_native=False)
    with ThreadPoolExecutor(workers) as pool:rows=list(pool.map(one,keys))
    example=defaultdict(list)
    for r in rows:
        if not r['reused_native']:r['scores'],r['errors']=assess.score_draw(r['sources'],panel,h,output=OUT)
        example[str(r['seed'])].append(r)
    e.write_json(OUT/'scores.json',dict(signature=assess.digest(frozen),panel_hash=plan['panel_hash'],results={'Example':example,'SkillOpt':control}))
    summary=assess.summary({'Skill-S':example,'SkillOpt':control},panel,seeds=base.SEEDS)
    summary['methods']['Example']=summary['methods'].pop('Skill-S')
    summary['per_training_seed']['Example']=summary['per_training_seed'].pop('Skill-S')
    summary['paired_set_delta_Example_minus_SkillOpt']=summary.pop('paired_set_delta_Skill_S_minus_SkillOpt')
    budget=compute_budget(base.SEEDS,owners)
    if any(budget['by_category'][m+' readout']['heuristic']!=162 for m in METHODS):raise ValueError('Missing attributed readout calls.')
    e.write_json(OUT/'budget.json',budget)
    e.write_json(OUT/'results.json',summary)
    return summary


def main(cmd):
    plan=replication_plan()
    status=pilot_report() if cmd in ('report','run') else gate()
    if status['status']!='pending':e.immutable(OUT/'decision.json',status)
    print(status)
    if cmd=='run' and status['status']=='pass':
        import fair_shared as h
        with (OUT/'.run.lock').open('a') as lk:
            fcntl.flock(lk,fcntl.LOCK_EX)
            if not (OUT/'results.json').is_file():replicate(h,plan)


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('command',choices=['validate','report','run'],default='validate',nargs='?')
    main(a.parse_args().command)
