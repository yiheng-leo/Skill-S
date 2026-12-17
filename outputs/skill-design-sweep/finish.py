"""Integrate full-code checks and equal-budget reuse of already collected trajectories."""
import json
from pathlib import Path
import statistics as st
import os
import tempfile
os.environ.setdefault('MPLCONFIGDIR',tempfile.mkdtemp())
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from analyze import ROOT, rows, grows, depths, depth, outer, avg, mdtable, table, read, forms, SKILLS, FAMILIES, best_at, fmt_rate

restart=[]
for c in SKILLS:
    for f in forms:
        trajectories=[read(ROOT/'history'/f'inner-{c}-{f}-{i}.json') for i in (1,2)]
        for n in (10,20):
            long=[best_at(t,n) for t in trajectories]
            half=[best_at(t,n//2) for t in trajectories]
            pair=max(half,key=lambda r:st.mean(r['design']))
            for s in ('select','audit'):
                restart.append(dict(concept=c,form=f,calls=n,split=s,single=st.mean(st.mean(i[s]) for i in long),restarted=st.mean(pair[s])))
table('equal-budget.csv',restart)
rdata=[[n,s,avg([r for r in restart if r['calls']==n and r['split']==s],'single'),avg([r for r in restart if r['calls']==n and r['split']==s],'restarted')] for n in (10,20) for s in ('select','audit')]
free=[];valid=[]
for concept in SKILLS:
    for family in FAMILIES:
        run=read(ROOT/f'python-{concept}-{family}.json')
        valid.append([concept,family,run['valid']])
        for entry in run['checkpoints']:
            free.append(dict(concept=concept,family=family,**entry))
good={(r['concept'],r['family']) for r in free}
for r in free:
    if r['n']>=3 and any(k not in r for k in ('select','audit')):good.discard((r['concept'],r['family']))
matched=[r for r in free if (r['concept'],r['family']) in good]
fdata=[]
for n in depths:
    rs=[r for r in matched if r['n']==n and 'select' in r and 'audit' in r]
    fdata.append([n,len(rs),avg(rs,'design'),avg(rs,'select'),avg(rs,'audit'),*[avg([r for r in rs if r['family']==f],'audit') if any(r['family']==f for r in rs) else None for f in FAMILIES]])
repair=read(ROOT/'paired-check.json')
def repair_stats(arm):
    rs=[r for r in repair if r['arm']==arm]
    total=sum(r['initial'].count(False) for r in rs)
    fixed=sum(sum(not ok and now for ok,now in zip(r['initial'],r.get('passed',[False]*3))) for r in rs)
    broken=sum(sum(ok and not now for ok,now in zip(r['initial'],r.get('passed',[False]*3))) for r in rs)
    full=sum(all(r.get('passed',[False])) for r in rs)
    return [arm,len(rs),fixed,total,broken,full]
rr=[repair_stats(a) for a in ('retry','decision-check','observed-feedback')]
def bestdepth(i):
    return next(row[0] for row in fdata if row[0]>=3 and row[i]>=max(r[i] for r in fdata if r[0]>=3)-0.5)
selected=bestdepth(3)
print('FREE',fdata,'valid',valid,'depth',selected,'repair',rr,'restart',rdata)
print('full individual 10→20',[(r['concept'],r['family'],r.get('select'),r.get('audit')) for r in free if r['n'] in (10,20)])
lines=['','## 原版内层自由写 Python 的复核','',
'使用项目原来的 design_heuristic、任务接口和隔离执行器。每次只为一个问题写一段完整 Python。两条 expanded 初始原则，各在三个问题上运行一次，每条轨迹提交 20 次。每轮只给设计集反馈。归一化分数与上文相同，每个检查点用设计集选出的程序。','',
mdtable(['提交数','完整轨迹','设计集','选择集','核查集','核查 TSP','核查 CVRP','核查 BP'],fdata),'',mdtable(['指导原则','问题','20 个草稿中设计集有效数'],valid),'',
f'从第 3 次开始，可在各检查点配对的轨迹为 {len(good)}/6。第 1 次单列有效数。从第 3 次起按选择集距最佳 0.5 分的约定，预算为 {selected}。这里每个原则和问题组合只跑一次。','',
'## 相同调用预算，重新开始有没有帮助','',
'仅用五项公式的两次已有独立轨迹。在每个原则与格式内，两次短搜索各保留设计集最优，然后再按设计集选一份；单次长搜索的成绩取两次独立长轨迹各自结果的平均，估计随机启动一次的期望。两边每次实际部署需同样的模型调用数。六组共用这些轨迹，此表为探索性回看。','',
mdtable(['总调用','数据','一条长搜索','两条半长搜索选一'],rdata),'',
'## 把方向写反后，一条具体检查有没有帮助','',
'探索性地挑出第一稿至少有一类问题未通过单调性检查的父草稿。三种修改方式从完全相同的草稿和设计分数起步，每个父草稿用两组匹配的生成种子重试。普通分支只要求修订；检查分支额外要求比较主要成本从 0.2 到 0.8 的两个动作，并检查其余特征变化时方向是否保持。第三个分支给出程序实际测到的错误分数对，再要求修正。每个分支各花一次调用。','',
mdtable(['分支','重写次数','修正的原错误','原错误总数','新引入的方向错误','三类全部通过的重写数'],rr),'',
'这里统计的多个问题来自同一响应，不是独立样本。这个对照只针对已出现方向错误的公式。','']
with (ROOT/'results.md').open('a') as out:out.write('\n'.join(lines))
fig,axes=plt.subplots(1,3,figsize=(11,3.6),layout='constrained')
series=[(depths,[avg([r for r in rows if r['n']==n],'selection') for n in depths],[avg([r for r in rows if r['n']==n],'audit') for n in depths],'Fixed scoring formula','Inner proposals'),
        (depths[1:],[x[3] for x in fdata[1:]],[x[4] for x in fdata[1:]],'Full Python heuristic','Inner proposals'),
        (list(range(7)),[r[1] for r in grows],[r[2] for r in grows],'Two-skill portfolio','Outer generation')]
for ax,(x,sel,audit,title,xlabel) in zip(axes,series):
    for y,l,c,m in ((sel,'Selection maps','#00796b','o'),(audit,'Audit maps','#ad5100','s')):
        ax.plot(x,y,'-',marker=m,ms=4,lw=1.6,color=c,label=l)
    ax.set(title=title,xlabel=xlabel,xticks=x)
    ax.grid(axis='y',alpha=.2);ax.spines[['top','right']].set_visible(False)
axes[0].set_ylabel('Mean score (higher is better)');axes[0].legend(fontsize=8)
fig.savefig(ROOT/'search-curves.png',dpi=175)

restart_free=[]
for c in SKILLS:
    for f in FAMILIES:
        orig=read(ROOT/f'python-{c}-{f}.json')['checkpoints']
        ten=next(r for r in orig if r['n']==10)
        five=next(r for r in orig if r['n']==5)
        other=read(ROOT/f'restart-{c}-{f}.json')['checkpoints'][0]
        candidates=[r for r in [five,other] if 'design' in r]
        if not candidates:continue
        chosen=max(candidates,key=lambda r:r['design'])
        if all(k in ten and k in chosen for k in ('audit','select')):
            restart_free.append(dict(concept=c,family=f,selected_start=1 if chosen is five else 2,one10=ten['audit'],two5=chosen['audit'],sel10=ten['select'],sel5=chosen['select']))
table('python-equal-budget.csv',restart_free)
print('full restarts',len(restart_free),*[avg(restart_free,k) for k in ('sel10','sel5','one10','two5')])
with (ROOT/'results.md').open('a') as out:
    out.write('\n## 把两次短搜索放回原版 Python 内层\n\n')
    out.write('在看到五项公式的重启结果后，每种原则、每个问题再独立启动一次五稿搜索。对照原轨迹的十稿，另一种方式用原轨迹前五稿和新轨迹五稿，两边各十次调用。按设计集挑优胜者。\n\n')
    out.write(mdtable(['原则','问题','1×10 核查分','2×5 核查分','入选的启动序号'],[[r['concept'],r['family'],r['one10'],r['two5'],r['selected_start']] for r in restart_free]))
    out.write('\n\n'+mdtable(['比较数','1×10 选择集','2×5 选择集','1×10 核查集','2×5 核查集'],[[len(restart_free),*[avg(restart_free,k) for k in ('sel10','sel5','one10','two5')]]])+'\n')
from cityu import strip_fence
from hashlib import sha256
diversity=[]
for concept in SKILLS:
    for family in FAMILIES:
        name=f'python-{concept}-{family}'
        docs=sorted((ROOT/'calls'/name).glob('*.json'),key=lambda p:int(p.stem))
        sources=[];losses=[];ids=[]
        for path in docs:
            response=read(path)['completion']
            ids.append(response['id'])
            source=strip_fence(response['choices'][0]['message'].get('content') or '')
            digest=sha256(source.encode()).hexdigest()
            sources.append(digest)
            score=read(ROOT/'python-scores'/name/('design-'+digest+'.json'))
            if all('score' in v for v in score):losses.append(tuple(round(x['score'],8) for x in score))
        diversity.append([concept,family,len(docs),len(set(ids)),len(set(sources)),len(set(losses))])
print('diversity',diversity)
with (ROOT/'results.md').open('a') as out:
    out.write('\n## 20 稿到底改了多少\n\n'+mdtable(['原则','问题','提交','不同返回 ID','不同代码文本','不同有效设计集成绩向量'],diversity)+'\n')
report=ROOT/'results.md'
body=report.read_text()
intro="""## 先读这四点

1. 原版 Python 搜索中，六条轨迹的设计集最佳程序都在前两稿出现。即使代码文字变化，五条轨迹的有效草稿在全部设计实例上都交出了完全相同的成绩向量。加到 20 步没有带来新赢家。
2. 同样每条 skill、每个问题花 10 次模型调用，试用两次独立启动、每次五稿，在六组中有三组核查成绩提高、三组持平。这里按设计集选程序，核查集只作核查。若目的是估计随机生成的平均表现，仍应单独报告重复间均值和波动。
3. 通用原则加操作顺序及理由值得保留。失败条件适合写成能让程序实际检查的行为。给模型反馈具体错误分数修正了 23/28 个原有错误，单纯提醒为 0/28。互补贡献取决于同组其他 skills 和地图分布，宜作为外层记录，附上选择集版本及伙伴。
4. 两个位置的外层试验中后几代选择集继续上升，核查集回落。较大的十条 skill 集合还没有对应的代数证据。先设短预算，保留每代记录。

"""
report.write_text(body.replace('# Skill-S 参数试验\n\n','# Skill-S 参数试验\n\n'+intro,1))
