"""Write the reranking follow-up report from frozen team results and logged calls."""
import csv
import json
from collections import Counter
from pathlib import Path
import statistics as st
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'rerank'
def read(p):return json.loads(p.read_text())
def tab(headers,items):
    def fmt(x):return f'{x:+.2f}' if isinstance(x,float) else str(x)
    return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|',*['| '+' | '.join(map(fmt,r))+' |' for r in items]])
def table(p,items):
    with p.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=items[0]);writer.writeheader();writer.writerows(items)
def main():
    banks=read(OUT/'shortlists.json');teams=read(OUT/'frozen.json');values=read(OUT/'scores.json');plan=read(OUT/'implementation-paths.json')
    ledger=[json.loads(x) for x in (ROOT/'usage.jsonl').read_text().splitlines()]
    scopes={}
    for rec in ledger:
        path=rec['path'].split('/inner/')
        if len(path)!=2:continue
        prefix=path[0].removeprefix('calls/')
        scopes.setdefault(prefix,Counter()).update(calls=1,input=rec['input_tokens'],output=rec['output_tokens'])
    registered=set();budget=[];rows=[];raw=[]
    for m,sd in teams.items():
        for seed,g in sd.items():
            b=banks[m][seed]
            shortlist_tags={f'followup-calibration/{k}/{seed}/{t}' for t in b['short'] for k in (1,2)}
            confirm_tags={plan[f'{seed}/{t}/{k}'] for team in g.values() for t in team for k in (1,2)}
            registered.update(shortlist_tags|confirm_tags)
            c=sum((scopes[t] for t in shortlist_tags),Counter())
            q=sum((scopes[t] for t in confirm_tags),Counter())
            newq=sum((scopes[t] for t in confirm_tags if t.startswith('followup-testgen/')),Counter())
            assert c['calls']==36 and q['calls']==len(confirm_tags)*6
            budget.append(dict(method=m,seed=seed,calibration_calls=c['calls'],calibration_input=c['input'],calibration_output=c['output'],confirm_calls_attributable=q['calls'],confirm_input=q['input'],confirm_output=q['output'],confirm_calls_new=newq['calls'],confirm_tokens_new=newq['input']+newq['output']))
            for k,team in g.items():
                v=values[m][seed][k]
                rows.append(dict(method=m,seed=seed,policy=k,mean=v['mean'],best_fixed=v['best_single'],complement=v['complement'],tail15=v['weakest'],tsp=v['family'][0],cvrp=v['family'][1],bp=v['family'][2],shared_original=len(set(team)&set(g['original']))))
    seen=sum((scopes[t] for t in registered if t.startswith('followup')),Counter())
    reused=sum((scopes[t] for t in registered if not t.startswith('followup')),Counter())
    table(OUT/'metrics.csv',rows);table(OUT/'token-usage.csv',budget)
    labels={'original':'原组合','shortlist-original':'六选三，按原成绩','shortlist-calibrated':'六选三，按两次新成绩'}
    group=list(labels)
    compact=[]
    for m in teams:
        for k in group:
            selected=[r for r in rows if r['method']==m and r['policy']==k]
            compact.append([m,labels[k],*[st.mean(x[q] for x in selected) for q in ['mean','best_fixed','complement','tail15','tsp','cvrp','bp']]])
    paired=[]
    for m in teams:
        for s in ['42','43','44']:
            old,costfree,new=[values[m][s][k] for k in group]
            paired.append([m,s,new['mean']-old['mean'],new['mean']-costfree['mean'],new['complement']-old['complement'],len(set(teams[m][s][group[2]])&set(teams[m][s][group[0]]))])
    lines=['# 同样的候选 skill，再让 agent 从头写两次，挑出的三条会更好吗？','',
    '原实验让我们怀疑，某条 skill 入选，有时是因为那一次碰巧写出了好程序。因此我们做了这一次后续试验。训练地图和原始候选文档继续使用，最终检验换成另外 72 道从未用于此前研究的新题。三个训练种子共享这批新题。','',
    '每种方法每个种子各有 21 个已走过的候选位置。SkillOpt 采用带 fast、slow 和 meta 的上游实现。它当时拒绝、但确实跑过的候选也有资格进入这次筛选。去掉完全相同的文档后，从原选择集成绩中贪心挑出覆盖面较好的六条。三种挑选方法的区别如下。','',
    '- **原组合**：沿用该方法训练中原来锁定的三条 skill。','- **六选三，按原成绩**：枚举六条中所有 20 种三条组合，按最初的选择集成绩选最强组合。这条对照只需已有成绩。','- **六选三，按两次新成绩**：每条候选在同一选择集重新测两次，每次针对 TSP、送货和装箱各写一份程序。先对每条 skill 的两次表现求均值，再比较那 20 种三条组合。每种方法每个种子都有 36 次等额的校准调用。','',
    '锁定全部组合后，测试时每条入选文档都重新写两组程序，每组每个问题允许连续写两稿，在原来的设计题上留优。先对同一条 skill 两次独立实现的每题成绩求平均，再在三条中选最强。程序是此前已经独立生成的读出程序或本次新生成的程序，均没有用校准时那两份程序来作最终检验。每种方法采用相同步骤。','',
    '## 新题结果','',tab(['方法','选法','三条逐题取优','固定用最强一条','互补增益','最弱15题','TSP','CVRP','BP'],compact),'',
    '各表项先在某个训练种子的 72 道新题上计算，再对三个种子取均值。互补增益为逐题取优减去整套新题上平均最好的固定一条。固定一条很弱时，这个差也会变大，所以同时列两列。','',
    '## 重挑后具体是哪一组变化','',tab(['方法','种子','重测选优减原组合','重测选优减免费六选三','互补增益减原组合','与原组合重合几条'],paired),'',
    '第二个分差将候选六条、三选枚举和题目保持一致，比较用两次新成绩和用原成绩选优。两次新成绩使用两个全新的单稿，而训练期间每个问题用连续两稿留优；分差同时包含独立重采样与内层搜索方式的影响。','',
    '## 运算量','',f"排除已缓存并在多个选法或方法间共享的返回，实际新增 {seen['calls']} 次模型调用，输入 {seen['input']:,}、输出 {seen['output']:,} tokens；另复用了 {reused['calls']} 次既有读出调用（输入 {reused['input']:,}、输出 {reused['output']:,}）。每种方法及种子的完整归属见 token-usage.csv。",'',
    '这些结果只适用于已有候选档案、上述六选三规则和此次新题。三个训练种子不足以说明某种后处理在其他随机种子或问题上确定更好。']
    noise=[]
    for method,by_seed in banks.items():
        for sd,b in by_seed.items():
            for t in b['short']:
                drafts=[read(ROOT/'records'/f'followup-calibration/{k}/{sd}/{t}.json')['selection'] for k in (1,2)]
                a,z=drafts
                good=[abs(x-y) for x,y in zip(a,z) if min(x,y)>-100]
                noise.append(dict(method=method,seed=sd,text_id=t,abs_mean_diff=abs(st.mean(a)-st.mean(z)),
                                 mean_valid_case_diff=st.mean(good) if good else None,
                                 failed1=sum(x==-100 for x in a),failed2=sum(x==-100 for x in z)))
    table(OUT/'calibration-noise.csv',noise)
    lines+=['','## 同一句 skill 的两次分数相差多少','',
    '取每条 skill 在 36 道选择题上的平均分，计算两次独立写程序所得平均分的绝对差，再看每种方法 18 条记录的中位数。完全失败的程序也按事先的 −100 规则计入。表中最后一列是至少一次有无效解的记录数。','',
    tab(['方法','记录数','差值中位数','差值平均数','至少一次失败'],[[m,len(ns),st.median(x['abs_mean_diff'] for x in ns),st.mean(x['abs_mean_diff'] for x in ns),sum(x['failed1']+x['failed2']>0 for x in ns)] for m in banks if (ns:=[x for x in noise if x['method']==m])])]
    from shared import digest, FAMILIES
    panel=read(OUT/'instances.json')
    bad=[]
    for m,data in teams.items():
        for seed,gs in data.items():
            for which,team in gs.items():
                count=[0,0,0]
                for t in team:
                    for k in (1,2):
                        srcs=read(ROOT/'records'/(plan[f'{seed}/{t}/{k}']+'.json'))['sources']
                        for j,f in enumerate(FAMILIES):
                            raw=read(OUT/'scores'/(digest([srcs[f],panel[j::3]])+'.json'))['raw']
                            count[j]+=sum('error' in v for v in raw)
                bad.append(dict(method=m,seed=seed,policy=which,failed_tsp=count[0],failed_cvrp=count[1],failed_bp=count[2],case_executions=432))
    table(OUT/'confirmation-validity.csv',bad)
    lines+=['','## 有多少程序在新题上报错','',
        '每种选法在三个训练种子共执行 1,296 次：每种子三条 skill，每条写两组程序，每组做 72 道题。下列数字统计报错的实例执行次数。一份坏程序可能同时使整个问题的 24 道题失败。失败按 −100 计入所有成绩。','',
        tab(['方法','选法','TSP 失败数','CVRP 失败数','装箱失败数'],[[m,labels[g],*[sum(r[k] for r in bad if r['method']==m and r['policy']==g) for k in ('failed_tsp','failed_cvrp','failed_bp')]] for m in banks for g in group])]
    intro=["**这次再筛一次，有一点帮助，但没有改变两种方法的排位。** Skill-S 原组合在新题上的平均分是 −0.67，重新测过六条、再挑三条后是 −0.01。给 SkillOpt 同样机会，它也从 +3.06 提高到 +4.37。Skill-S 的提高主要来自种子 44；另外两个种子的平均分都略低。","",
    "Skill-S 的三条配合起来比单用其中最强一条多出 4.80 分，SkillOpt 多出 2.85 分。可是 Skill-S 最强单条本身平均只有 −4.82 分，低于 SkillOpt 的 +1.52。这说明这批 Skill-S 文档有彼此能补的部分，同时也更依赖这种互补，整个组合的成绩仍有差距。",""]
    lines[2:2]=intro
    (OUT/'results.md').write_text('\n'.join(lines)+'\n')
    print(tab(['method','policy','mean','best1','gain','tail','tsp','cvrp','bp'],compact))
    print('paired',paired,'new',seen,'reused',reused)
if __name__=='__main__':main()
