"""Supplementary analysis on locked panels after the main test. No model requests.
Usage: run with the original study Python. Cache objective vectors only.
"""
import json,time,hashlib,shutil,sys,os
from pathlib import Path
from datetime import datetime,timezone,timedelta
from statistics import fmean
from collections import Counter
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT))
import fair_shared as env
from assess import digest,read
ZONE=timezone(timedelta(hours=8))
# Time limit withdrawn by the user. Preserve the space guard.
METHODS=['initial','native','skills','individual','free']
LABELS=['共同起点','SkillOpt','Skill-S 结构化','仅末轮按个人选','Skill-S 全文重写']
def check():
    while True:
        if shutil.disk_usage(ROOT).free<=40*2**30:raise SystemExit('Limit reached, partial cache retained')
        f=ROOT/'wiki-study/resources/latest.json'
        if time.time()-f.stat().st_mtime>140:raise SystemExit('No resource monitor')
        if not read(f)['paused_for']:break
        time.sleep(3)
def prior(m,s,docs):
    if m=='initial':
        out=[read(ROOT/f'records/fair-neutral-common/{s}/initial/{k}.json') for k in range(3)]
    elif m=='native':
        out=[read(ROOT/f'neutral-native/seed-{s}/chain-{k}/final.json') for k in range(3)]
    else:
        folder=ROOT/('free' if m=='free' else 'neutral-skills')/f'seed-{s}'
        if m=='individual':
            state=read(folder/'state.json')
            people={v['id']:v for v in state['members']}
            eligible=[people[i] for i in state['rounds'][-2]['retained']]+state['members'][-3:]
            people=[next(t for t in eligible if t['skill']==d) for d in docs]
        else:people=read(folder/'final.json')['docs']
        out=[read(ROOT/'records'/(u['tags'][0]+'.json')) for u in people]
    assert [v['skill'] for v in out]==docs
    return [v['sources'] for v in out]
def measure(z):
    best=[max(col) for col in zip(*z,strict=True)]
    return dict(mean=fmean(best),gain=fmean(best)-max(map(fmean,z)),invalid=sum(v==-100 for row in z for v in row))
def replay(z,draws):
    assert len(draws)==3 and len(z)==3 and all(len(t)==40 for t in z)
    assert all(len(v)==3 and all(len(t)==40 for t in v) for v in draws)
    ref=measure(z)
    new=[measure(v) for v in draws]
    actual=[max(col) for col in zip(*z)]
    switch=[]
    for trial in draws:
        selected=[]
        for i,(warm,cur) in enumerate(zip(zip(*z),zip(*trial))):
            indices=[j for j,a in enumerate(warm) if abs(a-actual[i])<1e-9]
            selected.append(fmean(cur[j] for j in indices))
        switch.append(fmean(selected))
    return dict(cache=ref['mean'],fresh=fmean(u['mean'] for u in new),oldchoice=fmean(switch),
       cache_gain=ref['gain'],fresh_gain=fmean(u['gain'] for u in new),
       cached_invalid=ref['invalid'],fresh_invalid=fmean(u['invalid'] for u in new))
def build():
    check()
    for b in (301,401):
        for name in ('free','neutral'):
            if not (ROOT/f'{name}-study/cohort-{b}/results.json').exists():raise SystemExit('Waiting for full main results')
    folder=HERE/'retention';folder.mkdir(exist_ok=True)
    tr=folder/'cache.jsonl';cached={}
    if tr.exists():
        for l in tr.read_text().splitlines():
            a=json.loads(l);cached[a['key']]=a['values']
    def assess(prog,panel):
        key=digest([prog,panel,'retain-code-paired-1'])
        if key not in cached:
            val=[]
            if prog.strip():
                for j in range(0,40,8):
                    check()
                    batch=panel[j:j+8]
                    result=env.execute(prog,batch)
                    for c,v in zip(batch,result,strict=True):
                        val.append(100*(env.evaluation.reference_cost(c)/v['cost']-1) if 'cost' in v else -100.)
            else:val=[-100.]*40
            assert len(val)==40
            with tr.open('a') as fp:fp.write(json.dumps(dict(key=key,values=val))+'\n')
            cached[key]=val
        return cached[key]
    out={m:{} for m in METHODS}
    for b in (301,401):
        for m in METHODS:
            check()
            d=ROOT/('free-study' if m=='free' else 'neutral-study')/f'cohort-{b}'
            panel=read(d/('panel.json' if m=='free' else 'instances.json'))
            saved=read(d/'scores.json');frozen=read(d/'frozen.json')
            assert saved['signature']==frozen['signature'] and digest(panel)==saved['panel_hash']
            for s,docs in frozen['docs'][m].items():
                rows=saved['results'][m][s]
                early=prior(m,s,docs);out[m][s]={}
                assert all(r['skill_sha']==digest(docs[r['slot']]) for r in rows)
                for f in ['tsp','cvrp','bp']:
                    ids=[i for i,v in enumerate(panel) if v['family']==f]
                    z=[assess(t[f],[panel[i] for i in ids]) for t in early]
                    draws=[[[next(r for r in rows if (r['rep'],r['slot'])==(p,k))['scores'][i] for i in ids] for k in range(3)] for p in (1,2,3)]
                    for k in range(3):
                        for r in rows:
                            if early[k][f]==r['sources'][f]:
                                assert all(abs(z[k][j]-r['scores'][i])<1e-7 for j,i in enumerate(ids))
                    out[m][s][f]=replay(z,draws)
                print(m,s,len(cached),flush=True)
    (HERE/'retain-code.json').write_text(json.dumps(out,indent=1))
    return out
def report(out):
    doc=['# 保存训练程序和只保存文字，差多少？','',
    '这是知道第一批测试结果后设计的补充比较，复用正式测试题。没有新增模型调用。每种方法各取最终 set 中的三条，同一条在每个问题上只用一份程序。','',
    '- **保留程序** 直接用当时训练选出的代码。Skill-S 当时每条独立实现了两次，公平起见固定用第一次的保留版本，不在两次之间再挑。SkillOpt 和初始版各用当时记录的那一次。每题看完三份程序再取最好。','- **按文字重写** 只给三条文字，为每条各写一次程序，每题直接取最好。把已有三轮各自的这种成绩再平均。主表先把同一条 skill 的分数平均后选人，这里为了对齐三份程序改为每轮分别算。','- **不换赢家** 先记录训练程序在同一张测试图上哪条赢，再看它的重写版。这列已经见过该图上的结果，并列者平均，只用来检验优势能否跟着文字保留。','',
    '| 方法 | 保留程序 | 按文字重写 | 重写减保留 | 不换赢家 | 重写更高的 seed 数 |','|---|---:|---:|---:|---:|---:|']
    details=[]
    for m,label in zip(METHODS,LABELS):
        vals=out[m]
        assert len(vals)==6
        def mean(key,rows):
            return fmean(q[key] for row in rows for q in row.values())
        def gain(seed):return mean('fresh',[seed])-mean('cache',[seed])
        full=[mean(k,vals.values()) for k in ('cache','fresh','oldchoice')]
        old,new,switch=full
        doc.append(f'| {label} | {old:.3f} | {new:.3f} | {new-old:+.3f} | {switch:.3f} | {sum(gain(v)>1e-8 for v in vals.values())}/6 |')
        details.append('| '+label+' | '+' | '.join(f'{gain(vals[k]):+.3f}' for k in sorted(vals))+' |')
    doc+=['','## 每次重写的均分减保留代码的均分','',
    '| 方法 | 301 | 302 | 303 | 401 | 402 | 403 |','|---|---:|---:|---:|---:|---:|---:|']+details+['',
    '这里的训练代码参与过选 skill。部署时重写需要额外的模型调用，直接运行旧代码不用。两种做法的候选数量相同，成本不相同。比较只适用于现在的接口。若要说明保留设计知识的特殊价值，需要在旧代码无法直接用于新接口时再检验。','',
    '所有历史代码只在项目隔离的 WASI 环境内执行，并由主机复算每一步决策。程序无效仍记 −100，没有替换参考答案。[脚本](retain_code.py) · [分项成绩](retain-code.json)']
    (HERE/'retain-code.md').write_text('\n'.join(doc)+'\n')
    print('\n'.join(doc[8:15]))
if __name__=='__main__':
    report(build())

