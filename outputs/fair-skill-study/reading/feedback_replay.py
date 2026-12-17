"""Diagnostic only: reconstruct which design examples would have been highlighted.
Choices for round g depend on the previous set and its logs only. Candidates are
the original ones. A change in diagnostic recall is not an effect of retraining.
"""
from collections import defaultdict
from statistics import fmean
from turnover import ROOT,HERE,read,FAMS,allpaths
from hard_cases import evaluate
import json
NAMES={'old':'当前最低 4 题','rotate':'每类轮换 2 题','split':'每类分歧最大 2 题','mix':'每类 1 弱 + 1 分歧','uniform':'随机 4 题的期望'}
def select(indices,base,records,old,g,seen,cases):
    def spread(i):
        # Measures the range across credible performed scores, excluding
        # rule copies that were invalid in either of the two implementations.
        vals=[m['design_both'][i] for m in old if all(x[i]>-100 for x in records[m['id']])]
        return max(vals)-min(vals) if len(vals)>=2 else 0.
    sets={'old':sorted(indices,key=base.__getitem__)[:4],'rotate':[],'split':[],'mix':[]}
    groups=sorted({cases[i]['group'] for i in indices})
    assert len(groups)==2
    for key in groups:
        sub=[i for i in indices if cases[i]['group']==key]
        assert len(sub)==14
        for method in ['rotate','split','mix']:
            def rank(i):
                if method=='rotate':return (seen[method][i],base[i],i)
                if method=='split':return (-spread(i),seen[method][i],i)
                return (base[i],seen[method][i],i)
            pos=sorted(sub,key=rank)
            if method=='mix':
                sets[method].extend([pos[0],min(pos[1:],key=lambda i:(-spread(i),seen[method][i],i))])
            else:sets[method].extend(pos[:2])
    for k,idx in sets.items():
        assert len(set(idx))==4
        for i in idx:seen[k][i]+=1
    return sets
def simulate(arm):
    cases=read(ROOT/'instances.json')['design']
    audit={(z['seed'],z['round'],z['i']):z for z in evaluate(arm)}
    for s in allpaths():
        state=read(ROOT/arm/f'seed-{s}/state.json')
        lookup={r['id']:r for r in state['members']}
        seen=defaultdict(lambda:defaultdict(int))
        for g in range(1,6):
            old=[lookup[k] for k in state['rounds'][g-1]['retained']]
            assert all(int(m['id'][1:])<=3*g for m in old)
            logs={m['id']:[read(ROOT/'records'/(t.replace('fair-free/','fair-neutral-skills/')+'.json'))['design']
                if m['operator']=='initial' else read(ROOT/'records'/(t+'.json'))['design'] for t in m['tags']] for m in old}
            base=[max(m['robust_d'][i] for m in old) for i in range(len(cases))]
            for f in FAMS:
                indices=[i for i,c in enumerate(cases) if c['family']==f]
                groups=select(indices,base,logs,old,g,seen,cases)
                rows={i:audit[s,g,i] for i in indices}
                assert set(groups['old'])=={i for i,z in rows.items() if z['named']}
                for k,ids in [*groups.items(),('uniform',indices)]:
                    yield dict(method=k,seed=s,g=g,f=f,n=4,
                        hits=4*fmean(rows[i]['twice']>1e-8 for i in ids),
                        gain=4*fmean(rows[i]['twice'] for i in ids),
                        ids=[i//3+1 for i in ids] if k!='uniform' else [])
def aggregate(rows):
    out={}
    for b in [301,401]:
        if not {b,b+1,b+2}<=set(allpaths()):continue
        section={}
        for f in FAMS:
            means={}
            for m in NAMES:
                sub=[r for r in rows if r['seed'] in (b,b+1,b+2) and r['method']==m and r['f']==f]
                assert len(sub)==15
                means[m]=dict(hits=sum(v['hits'] for v in sub),gain=sum(v['gain'] for v in sub)/60,
                              unique_by_seed=[len({i for r in sub if r['seed']==s for i in r['ids']}) for s in (b,b+1,b+2)])
            section[f]=means
        out[b]=section
    return out
def main():
    lines=['# 假如当时换四道题给 agent 看，会选到更有用的例子吗？','',
      '**只重放旧记录，没有重训。** 我们保留每轮真实提出的三份新文本，检查不同的挑题方法会把哪些例子拿出来。如果新候选的两次独立实现都超过旧 set 里该题最高的两次均分，就把这道题记为一次命中。高命中只表示容易展示可重复的进步，无法证明换了提示后能得到更好的新 skill。','',
      '每个问题有两个分组。比如 CVRP 分普通容量和较小容量。原规则直接选相对参考分最低的 4 题。第二种每组先选历史上出现最少的，再选分低的。第三种每组选现有三条 skill 得分相差最大的两题，只使用两次都有效的成员。第四种每组选最低的一题，外加另一道分歧最大题。最后一行是从 28 题随机选 4 题的数学期望。','',
      '每一格表示 3 个 seed × 5 轮 × 每轮 4 次展示共 60 次中的命中数。同一实例可以重复出现。选择时只看前一轮 set 和既有记录。打分才打开该轮提案。两批种子使用相同的设计题。这是看过第一批问题后提出的分析。']
    reports={}
    for arm,title in [('neutral-skills','结构化'),('free','全文重写')]:
        result=aggregate(list(simulate(arm)));reports[arm]=result
        for b,data in result.items():
            lines+=['',f'## {title}，seed {b}–{b+2}','','| 给模型看的例子 | TSP | CVRP | bin packing |','|---|---:|---:|---:|']
            for k,name in NAMES.items():
                lines.append('| '+name+' | '+' | '.join((f"{data[f][k]['hits']:.1f}" if k=='uniform' else str(round(data[f][k]['hits']))) for f in FAMS)+' |')
    lines+=['','应和 hard-cases.md 一起看。不能把容易命中当成唯一目标。始终没解决的题可能最需要新办法。为避免只追低分或只追易得分的题，可以给两类题各留位置。要证明这一点得重新训练，保持双方预算和起始文本不变。']
    (HERE/'feedback-replay.md').write_text('\n'.join(lines)+'\n')
    (HERE/'feedback-replay.json').write_text(json.dumps(reports,indent=1))
    print('\n'.join(s for s in lines if s.startswith('|') or s.startswith('##')))
if __name__=='__main__':main()
