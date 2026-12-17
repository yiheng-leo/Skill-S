"""Compare actual study token budgets using only observed completed validation rounds."""
import argparse
import csv
from collections import Counter,defaultdict
import hashlib
import json
import os
from pathlib import Path
from statistics import fmean,stdev
ROOT=Path(__file__).resolve().parent
SEEDS=(42,43,44)
METHODS=('Skill-S','SkillOpt','SkillOpt (fast + slow/meta)','Fixed text')
FULL=METHODS[2]
STAGES=('initial','fast-0001','fast-0002','fast-0003','fast-0004','slow-02','fast-0005','fast-0006','slow-03')
def read(p):return json.loads(p.read_text())
def artifact(path,rows):
    if not rows:return
    with path.open('w',newline='') as handle:
        out=csv.DictWriter(handle,fieldnames=rows[0]);out.writeheader();out.writerows(rows)
def assign(path):
    parts=Path(path).parts
    if parts[0]!='calls':return None
    arm,slot=parts[1:3]
    if arm=='skills':
        if slot not in {f'{s}-sequential' for s in SEEDS}:return None
        g=(int(parts[3].split('-')[1])-1)//3
        return ('Skill-S',int(slot.split('-')[0]),g) if g<=6 else None
    if not slot.isdecimal() or int(slot) not in SEEDS:return None
    seed=int(slot)
    if arm=='initial':return 'shared',seed,0
    if arm=='fixed':return 'Fixed text',seed,int(parts[3])
    if arm=='skillopt-full':
        stage=parts[5] if parts[4]=='optimizer' else parts[4]
        if stage not in STAGES:raise ValueError(f'Unknown full optimizer stage: {path}')
        g=STAGES.index(stage)
        # The epoch's teacher-only update is completed after the gate. Attribute
        # it to its enclosing slow round under an end-of-round cost convention.
        return (FULL,seed,g) if g<=6 else None
    if arm=='skillopt':
        key=parts[4]
        if key=='optimizer': return 'SkillOpt',seed,int(parts[5])
        if key.startswith('step-'):return 'SkillOpt',seed,int(key.split('-')[1])
        raise ValueError(f'Unknown main optimizer path: {path}')
    return None

def portfolio(members):
    vectors=[m['selection'] for m in members]
    if len(vectors)!=3 or any(len(v)!=36 for v in vectors):raise ValueError('Incomplete selection vector')
    return fmean(max(contenders) for contenders in zip(*vectors))

def current(method,seed):
    initial=[ROOT/'records'/'initial'/str(seed)/f'{i}.json' for i in range(3)]
    if any(not p.exists() for p in initial):return []
    rows=[portfolio([read(p) for p in initial])]
    if method=='Skill-S':
        p=ROOT/'skills'/f'{seed}-sequential.json'
        if not p.exists():return rows
        data=read(p)
        members={m['id']:m for m in data['candidates']}
        for step in data['history'][5::3]:
            rows.append(portfolio([members[k] for k in step['retained']]))
    elif method=='Fixed text':
        p=ROOT/'control'/f'{seed}.json'
        if not p.exists():return rows
        d=read(p)
        for i in range(3,len(d)-2,3):rows.append(portfolio([r['retained'] for r in d[i:i+3]]))
    elif method==FULL:
        base=ROOT/'opt-full'/f'seed-{seed}'
        members=[read(p) for p in initial]
        for g,stage in enumerate(STAGES[1:7],1):
            for i in range(3):
                chain=base/f'chain-{i}'
                hist=chain/'history.json'
                if hist.exists():
                    members[i]=read(hist)[g]
                    continue
                kind,idx=stage.split('-')
                entry=(chain/'native'/'steps'/f'step_{idx}' if kind=='fast' else chain/'native'/'slow_update'/f'epoch_{idx}')
                record=entry/('step_record.json' if kind=='fast' else 'slow_result.json')
                if not record.exists():return rows
                # During a live partial run, only credit a slow round once its
                # same-epoch meta stage is complete, as required by our pricing.
                if kind=='slow' and not (chain/'native'/'meta_skill'/f'epoch_{idx}'/'meta_skill_result.json').is_file():return rows
                if read(record).get('action','skip').startswith('accept'):
                    key=hashlib.sha256((entry/'candidate_skill.md').read_bytes()).hexdigest()[:20]
                    members[i]=read(chain/'members'/(key+'.json'))
            rows.append(portfolio(members))
        ref=base/'frozen.json'
        if ref.exists() and any(abs(a-b)>1e-8 for a,b in zip(rows,read(ref)['21']['scores'])):
            raise RuntimeError('Mismatch with native fast/slow 21-slot frozen prefix')
    else:
        base=ROOT/'opt'/f'seed-{seed}'
        for step in range(1,7):
            candidates=[]
            for i in range(3):
                chain=base/f'chain-{i}';v=chain/'native'/'skills'/f'skill_v{step:04d}.md'
                state=chain/'native'/'history.json'
                if not v.exists() or not state.exists():return rows
                history=read(state)
                if not any(r.get('step')==step for r in history):return rows
                key=hashlib.sha256(v.read_text().encode()).hexdigest()[:20]
                candidates.append(read(chain/'members'/(key+'.json')))
            rows.append(portfolio(candidates))
    return rows

def make(out,partial):
    out.mkdir(exist_ok=True,parents=True)
    ledger=defaultdict(Counter)
    for line in (ROOT/'usage.jsonl').read_text().splitlines():
        call=json.loads(line);entry=assign(call['path'])
        if entry:
            ledger[entry].update(calls=1,prompt=call['input_tokens'],completion=call['output_tokens'])
    timelines={};rows=[];totals=[];common=read(ROOT/'curves.json') if (ROOT/'curves.json').exists() else None
    for m in METHODS:
        for seed in SEEDS:
            vs=current(m,seed)
            if len(vs)!=7 and not partial:raise ValueError(f'{m} seed {seed}: {len(vs)} of 7 checkpoints available. Use --partial for a preview.')
            if common and m in common and vs and any(abs(a-b)>1e-7 for a,b in zip(vs,common[m][str(seed)])):raise RuntimeError('Curve disagrees with frozen portfolio')
            if not vs:continue
            total=Counter();best=float('-inf');points=[]
            for g,v in enumerate(vs):
                delta=ledger[m,seed,g]+(ledger['shared',seed,0] if g==0 else Counter())
                if g==0 and delta['calls']!=18:raise ValueError(f'Initializer budget not 18: {m}, {seed}, {delta}')
                # A native optimizer round can reuse identical evaluations or skip all edits.
                total+=delta;best=max(best,v)
                n=total['prompt']+total['completion']
                points.append((n,best))
                rows.append(dict(method=m,seed=seed,round=g,round_tokens=delta['prompt']+delta['completion'],cumulative_tokens=n,
                                 cumulative_input=total['prompt'],cumulative_output=total['completion'],calls=total['calls'],selection=v,best_selection=best))
            billed=sum((v for (group,s,g),v in ledger.items() if s==seed and group in (m,'shared')),Counter())
            totals.append(dict(method=m,seed=seed,last_round=len(vs)-1,completed_calls=total['calls'],input_tokens=total['prompt'],
                               output_tokens=total['completion'],completed_tokens=n,all_billed_including_unfinished=billed['prompt']+billed['completion']))
            timelines[m,seed]=points
    artifact(out/'rounds.csv',rows);artifact(out/'method-seed-tokens.csv',totals)
    if len(timelines)!=len(SEEDS)*len(METHODS):
        print('Awaiting initial portfolios.');return
    lower=max(points[0][0] for points in timelines.values());upper=min(points[-1][0] for points in timelines.values())
    if lower>=upper:
        print('No common positive-width token interval yet.',lower,upper);return
    thresholds=sorted({lower,upper}|{n for ps in timelines.values() for n,_ in ps if lower<n<upper})
    summary=[]
    for n in thresholds:
        for m in METHODS:
            ys=[next(y for budget,y in reversed(timelines[m,s]) if budget<=n) for s in SEEDS]
            summary.append(dict(tokens=n,method=m,mean_best=fmean(ys),sample_sd=stdev(ys),seed_42=ys[0],seed_43=ys[1],seed_44=ys[2]))
    artifact(out/'matched-budgets.csv',summary)
    last=[]
    for (method,seed),points in timelines.items():
        g=max(i for i,(n,_) in enumerate(points) if n<=upper)
        n,y=points[g]
        last.append(dict(method=method,seed=seed,shared_token_budget=upper,completed_round=g,
                         candidate_opportunities=3*(g+1),actual_tokens_at_checkpoint=n,best_selection=y))
    artifact(out/'common-endpoint.csv',last)
    os.environ.setdefault('MPLCONFIGDIR','/tmp/convergence-mpl')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(7.5,4.1),layout='constrained')
    for m,c in zip(METHODS,['#08665d','#94511d','#7651a4','#525d83']):
        entries=[r for r in summary if r['method']==m]
        x=[r['tokens']/1000 for r in entries];y=[r['mean_best'] for r in entries];s=[r['sample_sd'] for r in entries]
        ax.step(x,y,where='post',color=c,label=m,lw=2)
        ax.fill_between(x,[a-b for a,b in zip(y,s)],[a+b for a,b in zip(y,s)],step='post',color=c,alpha=.09)
    ax.set(xlabel='Cumulative training tokens (thousands)',ylabel='Best selection score',xlim=(lower/1000,upper/1000))
    ax.grid(axis='y',alpha=.22);ax.spines[['top','right']].set_visible(False);ax.legend(loc='best',frameon=False)
    fig.savefig(out/'token-convergence.png',dpi=190);fig.savefig(out/'token-convergence.pdf');plt.close(fig)
    text=f'''# 同样的 token 预算下，三种方法各走到了哪里？

每个种子从相同的三条 skill 和相同的三组初始程序开始。虽然最初的 18 次模型调用可以实际共享，本图为每种方法各计入一次完整的初始成本。后续统计所有真实返回的训练调用，包括写程序、修改 skill、SkillOpt 的反思及合并操作；从缓存复用结果没有新增 token。输入与输出 token 相加。不同模型服务对两者可能有不同定价，此轴衡量使用量。

每个点是一整轮结束时已实际测得的组合成绩，包括到该轮为止、该方法三个候选位置各自所用的 token。三个位置可能并行执行，此表按算法轮次累计。给定一个预算，只采用花费在预算以内的完整轮次，并取那些轮次中的最好成绩。在下一轮还没有全部付得起之前，该线保持水平。三个种子的成绩取平均，阴影为三次训练的样本标准差。

为了让每个点都确实有三次训练可比较，横轴仅画十二条方法及种子记录共有的区间：{lower:,} 至 {upper:,} tokens。左端是最贵的初始化，右端是十二条记录中最小的末端花费。没有用直线补点，也没有猜测超出已跑预算的表现。同一预算范围也展示原生快速加纵向更新的 SkillOpt（fast + slow/meta）。此版本限相同的 21 个候选机会：初始、fast 1、fast 2、fast 3、fast 4、slow 2、fast 5。Slow 2 的更新、验证和该 epoch 的教师 meta 调用全部计入 slow 2 轮末。后续 fast 6、slow 3、单独的开发试验和重新写程序的测评均不计入。
'''
    (out/'README.md').write_text(text)
    print('Common budget range',lower,upper)
    print('Scores at common upper bound:',[(x['method'],round(x['mean_best'],3)) for x in summary[-len(METHODS):]])
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--partial',action='store_true')
    parser.add_argument('--out',type=Path,default=ROOT/'tokens')
    args=parser.parse_args();make(args.out,args.partial)
