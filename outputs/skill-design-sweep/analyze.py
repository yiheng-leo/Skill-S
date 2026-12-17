"""Summarize paired checkpoints, adherence and portfolio trajectories from the saved calls."""
import csv
from collections import Counter
import json
import statistics as st
from pilot import ROOT, SKILLS, FAMILIES, SETS, REF, best_at, means

depths=[1,3,5,10,15,20]
forms=['short','workflow','expanded']
rows=[]
def read(path): return json.loads(path.read_text())
def table(name,rs):
    with (ROOT/name).open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rs[0]);writer.writeheader();writer.writerows(rs)
def avg(rs,k):return st.mean(r[k] for r in rs)
def block(rs):
    return [len(rs),round(avg(rs,'selection'),3),round(avg(rs,'audit'),3),round(avg(rs,'follow')*100,1)]
for concept in SKILLS:
    for form in forms:
        for rep in (1,2):
            hist=read(ROOT/'history'/f'inner-{concept}-{form}-{rep}.json')
            for n in depths:
                r=best_at(hist,n)
                rows.append(dict(concept=concept,form=form,rep=rep,n=n,selected=r['n'],design=st.mean(r['design']),selection=st.mean(r['select']),audit=st.mean(r['audit']),follow=st.mean(r['adherence']),**dict(zip(FAMILIES,means(r['audit'])))))
table('inner-checkpoints.csv',rows)
outer=[]
for rep in (1,2):
    for r in read(ROOT/f'outer-{rep}.json'):
        outer.append(dict(rep=rep,g=r['generation'],selection=st.mean(r['select']),audit=st.mean(r['audit']),skills=' + '.join(r['ids']),**dict(zip(FAMILIES,means(r['audit'])))))
table('outer-checkpoints.csv',outer)
drows=[[n,*block([r for r in rows if r['n']==n])] for n in depths]
depth=next(d for d,_,s,*_ in drows if s>=max(r[2] for r in drows)-.5)
fr=[[f,*block([r for r in rows if r['n']==depth and r['form']==f])] for f in forms]
grows=[[g,avg([r for r in outer if r['g']==g],'selection'),avg([r for r in outer if r['g']==g],'audit')] for g in range(7)]
gen=next(g for g,s,a in grows if s>=max(x[1] for x in grows)-.5)
records=[]
for p in sorted((ROOT/'history').glob('inner-*.json')):
    for r in read(p):
        if 'adherence' in r:
            for f,v in zip(FAMILIES,r['adherence']):
                records.append(dict(run=p.stem,family=f,n=r['n'],passed=int(v)))
table('proposal-adherence.csv',records)
def adherence(lo,hi,form=None):
    return st.mean(r['passed'] for r in records if lo<=r['n']<=hi and (form is None or form in r['run']))
usage=[json.loads(x) for x in (ROOT/'usage.jsonl').read_text().splitlines()]
tokens={k:sum(u[k] for u in usage) for k in ['input_tokens','output_tokens']}
print('depth',drows,'format',fr,'outer',grows,'choice',depth,gen,'adherence',[(a,b,adherence(a,b)) for a,b in [(1,5),(6,10),(11,15),(16,20)]], 'usage',len(usage),tokens)
def mdtable(headers,rows):
    lines=['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|']
    for row in rows:lines.append('| '+' | '.join(f'{x:.2f}' if isinstance(x,float) else str(x) for x in row)+' |')
    return '\n'.join(lines)
def summary(col,values,rs):
    return [[v,*[avg([r for r in rs if r[col]==v],k) for k in ('selection','audit',*FAMILIES)]] for v in values]
def fmt_rate(v): return f'{v*100:.1f}%'
lines=['# Skill-S 参数试验','', '这是固定五项打分函数的小规模 CityU 实测。每轮模型根据同一条通用 skill，为三个问题分别提出五个系数。确定性程序依据系数构造完整解。每条轨迹最多 20 次提交，后一次可见当前最优和最近三次提交的设计集反馈。每个检查点按设计集选出迄今最好的提交，再到独立地图评分。', '',
'每个问题有 6 个内层设计实例、6 个外层选择实例、10 个独立核查实例，共 66 个实例。相同实例用于所有比较。三类问题等权。每例得分为 100 ×（参考解成本 / 当前解成本 − 1），分数越高越好。TSP 和 CVRP 参考解用最近可行客户，装箱用 best fit。核查实例来自相同生成分布，与调参实例使用不同种子。','',
'## 内层搜索次数','',mdtable(['提交数','选择集','核查集','核查 TSP','核查 CVRP','核查 BP'],summary('n',depths,rows)), '',
f'两种原则 × 三种写法 × 两次独立生成，共 12 条轨迹。事先将距最佳选择集均值 0.5 分以内视为接近，取满足条件的最小预算，得到 {depth} 次。这个门槛是操作约定。均值变化不能证明每条轨迹已收敛。','',
'## 同一设计原则的三种写法','',
mdtable(['写法','选择集','核查集','核查 TSP','核查 CVRP','核查 BP'],summary('form',forms,[r for r in rows if r['n']==depth])), '',
'short 是核心原则，workflow 在相同原则上加操作顺序及理由，expanded 再加一条可检验的失败条件。按上表所选内层预算比较，每种写法有四条轨迹。','',
mdtable(['主原则','写法','核查重复 1','核查重复 2'],[[c,f,*[next(r['audit'] for r in rows if r['concept']==c and r['form']==f and r['rep']==p and r['n']==depth) for p in (1,2)]] for c in SKILLS for f in forms]),'',
'## 新草稿是否偏离指导','',
mdtable(['提交区间','short','workflow','expanded','总通过率'],[[f'{a}–{b}',*[fmt_rate(adherence(a,b,f)) for f in forms],fmt_rate(adherence(a,b))] for a,b in [(1,5),(6,10),(11,15),(16,20)]]),'',
'这些比例覆盖每轮新写的规则。local 检查其他条件固定时，增加眼前成本不能提高被选优先级，且规则确实对它敏感。future 对后续风险做同样检查。按打分函数在整个单位区间的斜率检验。这只检验一项必要条件。它无法证明主次顺序或整段自然语言被完全执行。','',
'## 外层保留两条 skill','',mdtable(['代','选择集','核查集','核查 TSP','核查 CVRP','核查 BP'],summary('g',list(range(7)),outer)),'',
f'第 0 代是两个 expanded 初始 skill。每代生成一条 LS 修改和一条 CS 补充，各用 3 次内层提交评估。先按平均分选第一条，再选使逐实例最好成绩的均值最高的第二条。跨两次运行，按距最佳选择集均值 0.5 分以内的规则会取第 {gen} 代。所有代数统计都以同一批选择实例留存，每个核查实例采用已选两条中的最佳值。此处测的是两个位置、三次内层提交的结果。','',
'## 可复查材料','',f'真实返回 {len(usage)} 次，输入 {tokens["input_tokens"]:,} tokens，输出 {tokens["output_tokens"]:,} tokens。calls/ 保存提示及回答，history/ 保存逐实例分数。protocol.txt 记录试验设置，三个 CSV 提供未平均的重复或草稿级记录。','',
'初始 skill 全文：','']
from pilot import text_for
for c in SKILLS: lines.extend([f'- **{c}**  {text_for(c,"expanded")}',''])
(ROOT/'results.md').write_text('\n'.join(lines)+'\n')
