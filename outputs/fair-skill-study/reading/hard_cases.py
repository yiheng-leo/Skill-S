"""Explore whether the 4 weak cases named per family still show observable headroom.
No test panel is opened. Uses only the design records on which proposals were made.
"""
import json
from pathlib import Path
from statistics import fmean
from collections import defaultdict,Counter
from turnover import ROOT,read,HERE,allpaths,FAMS
eps=1e-8
def evaluate(arm):
    rows=[]
    cases=read(ROOT/'instances.json')['design']
    assert len(cases)==84
    for seed in allpaths():
        hist=read(ROOT/arm/f'seed-{seed}/state.json')
        records=hist['members']
        assert len(records)==18
        lookup={m['id']:m for m in records}
        cache={m['id']:[read(ROOT/'records'/(t+'.json'))['design'] for t in m['tags']] for m in records[3:]}
        for g in range(1,6):
            old=[lookup[x] for x in hist['rounds'][g-1]['retained']]
            seen={m['skill'] for m in old}
            new=[]
            for m in records[3*g:3*g+3]:
                if m['skill'] not in seen:
                    seen.add(m['skill']);new.append(m)
            base=[max(m['robust_d'][i] for m in old) for i in range(84)]
            for fam in FAMS:
                indices=[i for i,c in enumerate(cases) if c['family']==fam]
                idx=sorted(indices,key=base.__getitem__)
                for rank,i in enumerate(idx):
                    lim=max(m['design_both'][i] for m in old)
                    candidate=[(min(v[i] for v in cache[m['id']])-lim,m) for m in new]
                    twice=max([0.]+[v for v,m in candidate])
                    once=max([0.]+[r[i]-lim for m in new for r in cache[m['id']]])
                    lo=max([0.]+[m['robust_d'][i]-base[i] for m in new])
                    csgain=max([0.]+[v for v,m in candidate if m['operator']=='CS'])
                    lsgain=max([0.]+[v for v,m in candidate if m['operator']=='LS'])
                    rows.append(dict(seed=seed,round=g,fam=fam,group=cases[i]['group'],i=i,
                     named=rank<4,base=base[i],boundary_tie=abs(base[idx[3]]-base[idx[4]])<eps,
                     tie=abs(base[i]-base[idx[3]])<eps,par=abs(base[i])<eps,
                     once=once,twice=twice,robust_gain=lo,cs=csgain,ls=lsgain))
    return rows
def summarize(rows):
    assert rows
    return dict(n=len(rows),tie=sum(r['boundary_tie'] for r in rows),par=sum(r['par'] for r in rows),
       **{k:sum(r[k]>eps for r in rows) for k in ('twice','once','cs','ls','robust_gain')},
       mean_twice=fmean(r['twice'] for r in rows),distinct=len(set(r['i'] for r in rows)))
def main():
    records={}
    lines=['# 提示里说的四道“难题”，真有可以补的空间吗？','',
    '每轮出新 skill 前，CS 和 LS 都会收到每个问题上旧 set 相对参考算法得分最低的 4 道 design 题的摘要，包括分组和旧成员的分数。每类共有 28 道。这里原样重建提示挑题的顺序，包括并列时的原顺序。','',
    '每轮只看三条新提案中有资格加入的不同文本。如果同一候选两次新生成的代码在该题上都超过旧 set 最佳成员的两次平均分，就记一次“两次都赢”。只有一次胜过也记进“至少一次”。新成员即便改善了一道题，也未必能挤掉旧成员。','',
    '| 版本 | 问题 | 反复点名的不同题数 | 与参考打平的点名次数 | 点名里至少一次赢 | 点名里两次都赢 | 其余题两次都赢 |','|---|---|---:|---:|---:|---:|---:|']
    for arm,title in [('neutral-skills','结构化'),('free','全文重写')]:
        rows=evaluate(arm)
        records[arm]={}
        for f in FAMS:
            a,b=[summarize([r for r in rows if r['fam']==f and r['named']==v]) for v in (True,False)]
            assert a['n']==4*5*len(allpaths()) and b['n']==6*a['n'] and a['twice']<=a['once']
            records[arm][f]={'named':a,'rest':b}
            lines.append(f"""| {title} | {f.upper() if f!='bp' else 'bin packing'} | {a['distinct']}/28 | {a['par']}/{a['n']} | {a['once']}/{a['n']} | {a['twice']}/{a['n']} | {b['twice']}/{b['n']} |""")
    lines+=['','同一道题可能反复被点名。每个 seed 5 轮，每轮 4 道。完整共同 seed 为 '+', '.join(map(str,allpaths()))+'。表中“打平”按原本用来排序的保守分数判断，其他列的胜负按未四舍五入的原始分数比较，容差 1e-8。','',
    '这个检查只能说明已经提出的候选有没有补到那些题。不能证明被点名使它们变好，也不能证明某张图没有其他改进办法。如果第 4 和第 5 道题同分，代码总会先选原列表中靠前的那道。可考虑下一轮在完全并列时按轮次轮换，再与原方法比较。','',
    '复算脚本 hard_cases.py。JSON 另存第 4 与第 5 同分的分组内题次、CS 和 LS 各自覆盖的题次。两种算子的提案数不同，不能只按覆盖次数判断哪个更强。']
    (HERE/'hard-cases.md').write_text('\n'.join(lines)+'\n')
    (HERE/'hard-cases.json').write_text(json.dumps(records,indent=1))
    print('\n'.join(l for l in lines if l.startswith('|')))
if __name__=='__main__':main()
