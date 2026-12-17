"""Identify role of a retained member in a matched program budget. Not a causal operator test."""
from equal_draws import read,HERE,ROOT,training,FAMILIES,transform,hashval,np,defaultdict,fmean
from third_slot import scores
import json
def main():
    tr=read(ROOT/'instances.json')['selection']
    output={}
    lines=['# 最后留下来的 CS 和 LS 成员，各补到了什么？','',
    '只看最后入选的一条 skill。先问一个具体问题。如果把给这条 skill 的一次写代码机会，转给另外两条里训练成绩较好的一条，整组会变好还是变坏？','',
    '每次保留 3 份程序，逐题取最好的结果。每个问题都根据自己的 12 道训练 selection 题从剩余两条中挑强者，重复使用它一次。三次生成编号的六种排列全部轮换，比较使用三种文字时的分数，减去把被考察成员换成重试时的分数。正数表示这条成员值得保留。在每条已入选的成员上都做一次。','',
    '| 版本 | 成员从哪里来 | 入选位置 | 平均增加 | TSP | CVRP | bin packing | 增加为正的位置数 |','|---|---|---:|---:|---:|---:|---:|---:|']
    for m,name,source in [('skills','结构化','neutral-skills'),('free','全文重写','free')]:
        entries=[]
        for b in (301,401):
            d=ROOT/('neutral-study' if m=='skills' else 'free-study')/f'cohort-{b}'
            q=read(d/('instances.json' if m=='skills' else 'panel.json'))
            frozen=read(d/'frozen.json')
            raw=read(d/'scores.json')
            assert raw['panel_hash']==hashval(q)
            for s,rows in raw['results'][m].items():
                docs=read(ROOT/source/f'seed-{s}/final.json')['docs']
                texts=[t['skill'] for t in docs]
                assert texts==frozen['docs'][m][s] and len(set(texts))==3
                Z=training(s,m,texts);X=transform(rows)
                for j,t in enumerate(docs):
                    info={}
                    for f in FAMILIES:
                        keep=[i for i in range(3) if i!=j]
                        chosen=max(keep,key=lambda i:Z[i,[h for h,c in enumerate(tr) if c['family']==f]].mean())
                        x=X[:,:,[h for h,c in enumerate(q) if c['family']==f]]
                        result=scores(x,[chosen,3-j-chosen,j])
                        info[f]=dict(backup=chosen,advantage=result['abc_aba'])
                    entries.append(dict(seed=s,id=t['id'],slot=j,op=t['operator'],by_family=info,
                          gain=fmean(u['advantage'] for u in info.values())))
        output[m]=entries
        assert len(entries)==18
        for op in ('initial','LS','CS'):
            selected=[v for v in entries if v['op']==op]
            if not selected:continue
            deltas=[fmean(x['by_family'][f]['advantage'] for x in selected) for f in FAMILIES]
            lines.append(f"| {name} | {op} | {len(selected)} | {fmean(deltas):+.3f} | "+' | '.join(f"{v:+.3f}" for v in deltas)+f" | {sum(r['gain']>1e-9 for r in selected)} |")
    lines+=['','一条入选成员只按最近产生它的算子分类。比如 CS 的父代也可能来自 LS。这里看到的差距还受到父代好坏、生成次数、能否入选、落在哪一轮的影响。不同位置共享许多程序。不能用它证明只用 CS 或只用 LS 会更好。全文重写还存在[回显与截断](text-integrity.md)。','',
    '建议在下一次同起点训练中加一条只用 LS 的对照，把 CS 的位置也用来做 LS，评估总数相同。即使单看成员时 CS 有帮助，仍要证明让 CS 参与搜索比把同样机会用于 LS 更有效。','',
    '脚本 [role_value.py](role_value.py) · [每条 skill 的明细](role-value.json)']
    (HERE/'role-value.md').write_text('\n'.join(lines)+'\n')
    (HERE/'role-value.json').write_text(json.dumps(output,indent=1))
    print('\n'.join(l for l in lines if l.startswith('|')))
if __name__=='__main__':main()
