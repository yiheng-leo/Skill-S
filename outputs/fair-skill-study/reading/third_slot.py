"""Retrospective comparison with at most three programs, no LLM or program execution."""
from equal_draws import np,read,training,ROOT,HERE,FAMILIES,hashval,transform
import itertools,json
from collections import defaultdict
from statistics import fmean
EPS=1e-9
ALL=[''.join(p) for p in itertools.combinations_with_replacement('ABC',3)]
NAMES={'initial':'共同起点','skills':'Skill-S 结构化','free':'Skill-S 全文重写','native':'SkillOpt','individual':'按个人选'}
def average(rows):return {k:fmean(row[k] for row in rows) for k in rows[0]}
def policy(z):
    assert z.shape[0]==3
    a=int(np.argmax(z.mean(1)))
    others=[k for k in range(3) if k!=a]
    b=max(others,key=lambda k:np.maximum(z[a],z[k]).mean())
    return [a,b,3-a-b]
def scores(x,order):
    assert sorted(order)==[0,1,2] and x.shape[:2]==(3,3)
    x=x[order]
    perm=list(itertools.permutations(range(3)))
    res={}
    for p in ALL:
        seq=[ord(c)-65 for c in p]
        if p=='AAB':seq=[0,1,0]
        out=np.stack([x[seq,list(idx)].max(0) for idx in perm])
        res[p]=float(out.mean())
    assert abs(res['AAA']-x[0].max(0).mean())<EPS
    gains={p:[] for p in 'ABC'}
    win={p:[] for p in 'ABC'}
    for i,j,k in perm:
        ab=np.maximum(x[0,i],x[1,j])
        for m,c in enumerate('ABC'):
            d=np.maximum(0,x[m,k]-ab)
            gains[c].append(d);win[c].append(d>EPS)
    # AAB is ABA with fixed first two entries. In expectation, the order is immaterial.
    for c,p in zip('ABC',('AAB','ABB','ABC')):
        res['extra_'+c]=float(np.mean(gains[c]));res['help_'+c]=float(np.mean(win[c]))
    assert abs(res['ABC']-res['AAB']-res['extra_C']+res['extra_A'])<EPS
    assert abs(res['ABC']-res['ABB']-res['extra_C']+res['extra_B'])<EPS
    res.update(abc_aba=res['ABC']-res['AAB'],abc_abb=res['ABC']-res['ABB'],abc_aaa=res['ABC']-res['AAA'],
      abc_best2=res['ABC']-max(res[p] for p in ALL if p!='ABC'),
      invalid_draws=int((x<=-100+EPS).any(axis=2).sum()), invalid_cases=int((x<=-100+EPS).sum()))
    return res
def study():
    train=read(ROOT/'instances.json')['selection']
    allres=defaultdict(dict)
    for base in [301,401]:
        for exp in ['neutral','free']:
            folder=ROOT/(exp+'-study')/f'cohort-{base}'
            if not (folder/'results.json').exists():continue
            panel=read(folder/('instances.json' if exp=='neutral' else 'panel.json'))
            saved=read(folder/'scores.json'); frozen=read(folder/'frozen.json')
            assert saved['signature']==frozen['signature'] and saved['panel_hash']==hashval(panel)
            for method,group in saved['results'].items():
                for seed,rows in group.items():
                    docs=frozen['docs'][method][seed];z=training(seed,method,docs)
                    assert all(hashval(docs[r['slot']])==r['skill_sha'] for r in rows)
                    x=transform(rows)
                    facts={};orders={}
                    for f in FAMILIES:
                        a=[j for j,r in enumerate(train) if r['family']==f]
                        b=[j for j,r in enumerate(panel) if r['family']==f]
                        assert (len(a),len(b))==(12,40)
                        orders[f]=policy(z[:,a])
                        facts[f]=scores(x[:,:,b],orders[f])
                    allres[method][seed]=dict(orders=orders,counts=len(set(docs)),averages=average(list(facts.values())),data=facts)
    return allres
def main():
    assert len(ALL)==10
    x=np.zeros((3,3,5));x[2]=2
    assert scores(x,[0,1,2])['abc_abb']==2
    assert abs(scores(x,[2,1,0])['abc_aba'])<EPS
    assert policy(np.array([[2.,2.],[3.,0.],[0.,2.]]))==[0,1,2]
    out=study()
    lines=['# 第三次机会该给第三条 skill 吗？','',
       '这是看过第一批自由文本结果以后做的探索。只读训练和已完成测试的分数。每次机会是一次完整的 inner search，包括初稿、一次修改、用 28 道 design 题保留一版。每题都准看完三份程序的结果取最好的。','',
       '对每次训练、每种问题，用它自己的 12 道 selection 题确定 A、B、C。先挑平均最好的 A，再挑与 A 搭配后逐题取最好、均分最高的 B，剩下叫 C。并列按位置靠前者。三种问题的 A 可以是不同的 skill。','',
       '固定头两次给 A 和 B，最后一次换人。ABC 是三条各用一次。ABA 是把最后一次再给 A，ABB 是再给 B。每条都有 3 次独立生成记录，把第 1、2、3 次的六种排列平均，每次保留 3 份程序。六种排列共享数据，不当作六次独立训练。与 [ABC 对 AAA](equal-draws.md) 中的 ABC 取样顺序不同。','',
       '| 方法 | seed 数 | AAA | ABA | ABB | ABC | ABC − ABA | ABC − ABB | 同时严格赢两边的 seed 数 |','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    details=[]
    for m,group in out.items():
        r=[se['averages'] for se in group.values()]
        a=average(r)
        count=sum(min(q['abc_aba'],q['abc_abb'])>EPS for q in r)
        lines.append(f"| {NAMES[m]} | {len(r)} | {a['AAA']:.3f} | {a['AAB']:.3f} | {a['ABB']:.3f} | {a['ABC']:.3f} | {a['abc_aba']:+.3f} | {a['abc_abb']:+.3f} | {count} |")
        details+=[f"### {NAMES[m]}",'','| seed | 对 ABA | 对 ABB | 对最有利的单条或两条 | 任何一题无效的程序数 / 27 |','|---|---:|---:|---:|---:|']
        for s,v in group.items():
            a=v['averages']
            details.append(f"| {s} | {a['abc_aba']:+.3f} | {a['abc_abb']:+.3f} | {a['abc_best2']:+.3f} | {sum(x['invalid_draws'] for x in v['data'].values())} |")
        details+=['','| 问题 | 第三次再给 A 多得 | 再给 B 多得 | 给 C 多得 | C 能帮上的比例 |','|---|---:|---:|---:|---:|']
        for f,t in zip(FAMILIES,['TSP','CVRP','bin packing']):
            a=average([g['data'][f] for g in group.values()])
            details.append(f"| {t} | {a['extra_A']:+.3f} | {a['extra_B']:+.3f} | {a['extra_C']:+.3f} | {a['help_C']:.1%} |")
        details+=['']
    lines+=['','这里的差值与主表的均分不是同一个量。若第三条赢了前两条的重试，也只能说明这次找到的三条在这个预算下有用，无法证明三个是最优 set 大小。','',
       '下方还做了一个刻意偏向对手的比较。允许它看完测试成绩后为整个问题挑最好的分配，三次全给同一条或分给两条，共九种选择。表内数值为 ABC 减去这个高标准。负数不能说明事先知道该怎么选。另列每个问题在原有两次机会之上增加的一次所带来的增分。','']+details
    (HERE/'third-slot.json').write_text(json.dumps(out,indent=1,allow_nan=False)+'\n')
    (HERE/'third-slot.md').write_text('\n'.join(lines)+'\n')
    print('\n'.join(lines[8:9+len(out)]))
if __name__=='__main__':main()
