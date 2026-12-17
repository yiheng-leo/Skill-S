"""Read audited data and lay out one short, searchable report. No model connections."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'abc-dec15'))
from report_tools import Doc,span,W,H,L,R,ink,muted,teal,rust,blue,accent,line,pale,mint,wh,steel,yell,f,d,M,width,HexColor
from collections import defaultdict,Counter
from statistics import fmean,stdev,median
import csv,json,math,io,re,os
os.umask(0o077)
DATA=ROOT/'analysis'
OUT=ROOT.parents[3]/'output'
DEST=OUT/'pdf/Skill-S-routing-H20.pdf'
TMP=ROOT.parents[3]/'tmp/pdfs/routing-h20'
TMP.mkdir(exist_ok=True,parents=True)
methods=('set','opt')
names={'set':'Skill-S','opt':'SkillOpt'}
colors={'set':teal,'opt':rust}
bleach={'set':'#C4E6DF','opt':'#F3D6C5'}
starts=('simple','detailed')
budgets=('equal','tokens')
N={'equal':3,'tokens':2}
families=('tsp','cvrp')
def load(k):
    with (DATA/(k+'.csv')).open(encoding='utf-8',newline='')as fd:return list(csv.DictReader(fd))
def filter_(rows,**kwargs):
    return [r for r in rows if all(r[k]==str(v)for k,v in kwargs.items())]
def one(rows,**kwargs):
    rr=filter_(rows,**kwargs)
    assert len(rr)==1, (kwargs,len(rr))
    return rr[0]
def num(rows,field,**kwargs):
    return float(one(rows,**kwargs)[field])
def avg(rows,field,**kwargs):
    return fmean(float(r[field])for r in filter_(rows,**kwargs))
def agg(rows,field,**kwargs):return sum(int(r[field]) for r in filter_(rows,**kwargs))
def cmp(a,b,metric='set',family='all',penalty=-100):
    return one(dat['contrasts'],start=a,comparison=b,metric=metric,family=family,penalty=penalty)
def vv(a,b,metric='set',**kw):
    row=cmp(a,b,metric,**kw)
    return tuple(float(row[k])for k in ('skill_s','skillopt','difference'))
def pn(x):return f'{x*100:.1f}%'
def pts(x):return d(x,3)
def mag(x):return f'{x/1e6:.2f}M'
def sign(x):return teal if x>1e-8 else rust if x< -1e-8 else steel
class RoutingDoc(Doc):
    def __init__(self):
        super().__init__()
        self.c.setTitle('Skill-S and SkillOpt  |  TSP & CVRP at matched budgets')
        self.c.setSubject('H20 routing experiment with two starting skills and three paired seeds')
    def start(self,topic,title,subtitle):
        if self.n:self.c.showPage()
        self.n+=1
        self.rect(0,0,W,4,teal)
        self.tx(L,32,'SKILL-S     /     '+topic.upper(),10.6,True,teal)
        self.tx(R,32,'TSP    +    CVRP       /       H20',10.5,True,muted,'right')
        self.tx(L,70,title,23,True,w=span)
        self.tx(L,97,subtitle,13.2,False,muted,w=span)
        self.rule(589)
        self.tx(L,607,'Skill-S   /   Routing study       •       3 paired seeds at 189 evaluations       •       Seeds 2 and 3 at matched token budgets',9.9,False,muted)
        self.tx(R,607,f'{self.n:02d}',10.5,True,teal,'right')
        self.c.bookmarkPage('s'+str(self.n));self.c.addOutlineEntry(topic,'s'+str(self.n))
    def sub(self,y,txt):
        self.tx(L,y,txt,14.8,True,teal,w=span)
    def small(self,y,txt):
        self.tx(L,y,txt,11.7,False,muted,w=span)
    def seg(self,xy,col,thick=1,dashes=None,opacity=1):
        if len(xy)<2:return
        ctx=self.c
        ctx.saveState()
        ctx.setStrokeColor(HexColor(col));ctx.setLineWidth(thick);ctx.setStrokeAlpha(opacity)
        ctx.setLineCap(1);ctx.setLineJoin(1)
        if dashes:ctx.setDash(dashes)
        path=ctx.beginPath();path.moveTo(xy[0][0],H-xy[0][1])
        for x,y in xy[1:]:path.lineTo(x,H-y)
        ctx.drawPath(path,stroke=1,fill=0)
        ctx.restoreState()
    def dot(self,x,y,col,r=2.1):
        self.c.setFillColor(HexColor(col));self.c.circle(x,H-y,r,stroke=0,fill=1)
    def legend(self,x,y,sequence):
        for label,color in sequence:
            self.seg([(x,y-3.3),(x+20,y-3.3)],color,2.1);self.dot(x+10,y-3.3,color,2.25)
            x+=26+self.tx(x+26,y,label,11,True,color)+19
    def mid(self,x,y,s,size=12,b=False,col=ink,w=370):self.tx(x,y,s,size,b,col,'center',w)
def plan(q):
    q.start('Method','一条 skill 怎样变成一组可比较的程序','每个 seed 都做两次独立对比。Simple 从一句简单原则出发，Detailed 还给出模拟后续路线的步骤。每次两边拿到同一份 S0。')
    q.sub(128,'每次只给 agent 一条 skill。它要给两个问题分别写程序')
    q.lines(152,[
        '以 TSP 为例，agent 写出 H1，在 28 张 design 地图上得到分数。接着它看同一条 skill、H1 和反馈，写 H2。',
        '一直改到 H20，每次都接着上一稿改。最后回看 20 稿，先选失败最少的，再选平均分最高的，平分留较早的一稿。',
        '把这一稿放到另外 12 张 selection 地图上。CVRP 也独立走一遍。两边共写 40 稿，合起来算 1 次 evaluation。'],12.4,20)
    q.sub(225,'两边各有 189 次机会，最后都交 3 条 skill')
    q.tbl(239,['Method','如何使用 189 次机会','如何留下 3 条'],[
        ['Skill-S','63 条候选，每条独立评估 3 次','保留一起做题表现好的 3 条'],
        ['SkillOpt','3 条独立训练线，每条最多 63 次','每条训练线各交 1 条']], [120,355,319],rh=26,sz=12.2,left=3)
    q.lines(338,[
        'Skill-S 从 S0 生成两个变体，凑成 3 条。之后训练 20 代，每代提出 3 条新 skill，把新旧 6 条放在一起，留下 3 条。',
        'SkillOpt 的每条训练线跑 21 个 epochs。首次评估 1 次，加上 42 次 fast update 和 20 次 slow update，共 63 次。',
        '每个 epoch 用两个 batch。每批含 14 张 TSP、14 张 CVRP。重复文本、跳过和拒绝的提案都占用机会。'],12.3,20)
    q.sub(413,'同一批地图分三份，各有不同用途')
    q.tbl(426,['Split','TSP','CVRP','作用'],[
        ['Design','28','28','反馈给 agent，挑出每次搜索中最好的一稿'],
        ['Selection','12','12','比较候选 skill，决定谁能留下'],
        ['Test','40','40','训练结束后，用新程序在新地图上比较']], [140,100,100,454],rh=24,sz=12,left=4)
    q.small(545,'TSP 有 20 或 36 个城市，分 uniform 和 clustered。CVRP 有 16 或 28 个客户，容量为 40 或 18。每种组合有 7 / 3 / 10 张图。')
    q.small(565,'同一条 S0 的前三次搜索由两边共用。三组 seed 共用 80 张 test 地图。每个问题各占总分的一半。')
def selection(q):
    q.start('Selection','Skill-S 怎样决定保留哪三条','一条 skill 是给 agent 的设计知识。Inner loop 改 Python 程序，outer loop 用程序的表现来改 skill 的文字。')
    q.sub(127,'同一份格式，允许不同的知识')
    q.lines(150,['两种起点都用五部分。Summary / Guidance 说核心想法，Applicable Scenarios 说适用条件，Decision Logic 解释取舍，',
                  'Workflow 写操作步骤，Tips / Knowledge 总结经验。可以写任务名、公式、伪代码。每份文档最多 24,000 个字符。'],12.2,20)
    q.sub(204,'每代的三个新候选从哪里来')
    q.tbl(217,['Operator','在 20 代中使用','要解决的问题'],[
        ['CS','20 次','找出整个 set 做得差的题，提出一种不同的策略。'],
        ['LS','16 次','找出一条 skill 的弱点，保留它原本有效的思路。'],
        ['LR','12 次','只修改一处关键判断，保留其他有效内容。'],
        ['SYN','12 次','比较两条 skill 的长处，把有用的知识写成一套连贯的做法。']], [122,146,526],rh=24,sz=11.9,left=3)
    q.lines(358,['Knowledge transfer 会从此前试过的候选中找一个例子，包括已淘汰的 skill。只看 design 反馈，在选定问题的 8 张弱项',
                  '地图上找表现较稳定的候选，给 agent 看它三次中较差的实现。它可以借鉴，也可以放弃。两边都没有额外的解题提示。'],12.2,20)
    q.sub(409,'6 选 3，最多比较 20 种组合')
    q.lines(433,['先选 design 上出现失败的 skill 数量最少的组合。再看两项成绩，各占一半。每项里 design 和 selection 也各占一半。',
                  '第一项，先用三次实现的平均分占 75%、最低分占 25% 算每条 skill 的分数，再按每张图取最高分。',
                  '第二项，在每张图上用两次实现选 skill，用留出的另一次打分。三条 skill 分别轮换，取所有 27 种搭配的平均。'],12.2,20)
    q.note(500,['若两项合起来仍平分，再比较单条 skill 的平均表现。重复文本先合并，凑不满 3 个位置时才补位。',
                'SkillOpt 沿用原训练器的编辑和接受流程。每条训练线独立比较自己的 selection 表现，最后再把三条放在一起。'],65,12.1)


def axes_y(values):
    low,high=min(values),max(values)
    if high-low<.15:
        mid=(low+high)/2
        low,high=mid-.1,mid+.1
    scale=(high-low)/3.95
    order=10**math.floor(math.log10(scale))
    step=next(x*order for x in (1,1.25,1.5,2,2.5,3,4,5,6,7.5,8,10)if x*order>=scale)
    bottom=math.floor((low-step*.10)/step)*step
    top=math.ceil((high+step*.10)/step)*step
    ticks=[bottom+i*step for i in range(round((top-bottom)/step)+1)]
    return bottom,top,ticks
def draw_panel(q,x0,y0,w,h,title,series,xticks,*,ylimits=None,small=False):
    # series contains independent observed points. No fitted or hand-smoothed curves.
    left=x0+43;right=x0+w-13;top=y0+23;btm=y0+h-19
    q.tx(x0,y0+9,title,11.5 if small else 12.5,True,ink,w=w)
    all_y=[v for it in series for _,v in it['points']]
    lower,upper,ticks=axes_y(all_y) if ylimits is None else ylimits
    start=min(t[0]for t in xticks);end=max(t[0]for t in xticks)
    px=lambda v:left+(right-left)*((v-start)/(end-start))
    py=lambda v:btm-(btm-top)*((v-lower)/(upper-lower))
    for v in ticks:
        y=py(v)
        q.rule(y,left,right,muted if abs(v)<1e-8 else line,.6 if abs(v)<1e-8 else .45)
        q.tx(left-7,y+3,('0'if abs(v)<1e-8 else f'{v:.3f}'.rstrip('0').rstrip('.')),9.1,False,muted,'right',39)
    for u,t in xticks:
        xx=px(u)
        q.mid(xx,btm+15,t,9.2,False,muted,36)
    for it in series:
        pairs=it['points']
        assert all(start-.00001<=v<=end+.00001 and lower-.00001<=y<=upper+.00001 for v,y in pairs)
        pts_=[(px(u),py(v))for u,v in pairs]
        if it.get('shared') and len(pts_)>=2:
            q.seg(pts_[:2],it['color'],it.get('thick',1.9)*.7,[2,2],it.get('alpha',1.))
            pts_=pts_[1:]
        q.seg(pts_,it['color'],it.get('thick',1.9),it.get('dash'),it.get('alpha',1.))
        if it.get('dots',True):
            for x,y in pts_:q.dot(x,y,it['color'],it.get('r',1.5))
def interval(q,x,y,delta,span_,sc=115):
    q.seg([(x-sc,y),(x+sc,y)],line,.7)
    q.seg([(x,y-5),(x,y+5)],muted,.65)
    x2=x+delta/max(span_,1.e-6)*sc
    q.seg([(x,y),(x2,y)],sign(delta),2.4)
    q.dot(x2,y,sign(delta),3.1)
def curves(q):
    q.start('Training curves','训练时，被保留的三条 skill 一起能拿多少分','这里看 24 张 selection 地图，分数越高越好。图上显示当时还在 set 里的三条 skill。每次换人后，分数也可能下降。')
    q.legend(L,124,[('Skill-S',teal),('SkillOpt',rust)])
    q.tx(R,124,'细线为各 seed，粗线为 3 个 seed 的平均值',11.4,False,muted,'right')
    for col,a in enumerate(starts):
        traces=[]
        for m in methods:
            arr=[]
            for seed in range(91801,91804):
                base=filter_(dat['training'],start=a,method=m,seed=seed)
                line1=sorted([(int(rr['opportunities']),float(rr['selection']))for rr in base if int(rr['opportunities'])<=189])
                assert len(line1)==21
                line1.insert(0,(3,float(base[0]['shared_start'])))
                arr.append(line1)
                traces.append(dict(points=line1,color=colors[m],alpha=.28,thick=.87,dots=False,shared=True))
            trace=[(xx[0][0],fmean(v[1]for v in xx))for xx in zip(*arr,strict=True)]
            traces.append(dict(points=trace,color=colors[m],thick=2,dots=True,r=1.45,shared=True))
        traces.append(dict(points=trace[:1],color=ink,dots=True,r=2.7))
        t=sorted(traces,key=lambda z:z.get('alpha',1))
        draw_panel(q,L+col*410,143,381,187,a.capitalize()+' start',t,[(j,str(j))for j in (3,45,81,117,153,189)])
    q.mid(W/2,350,'Cumulative evaluation opportunities',11.8,True)
    rows=[]
    for a in starts:
        for m in methods:
            ref=avg(dat['training'],'shared_start',method=m,start=a,opportunities=9)
            rows.append([a.capitalize(),names[m],f(ref)]+[f(avg(dat['training'],'selection',method=m,start=a,opportunities=j))for j in (9,45,90,135,189)])
    q.tbl(364,['Initial skill','Method','3   /   S0','9','45','90','135','189'],rows,[135,123,98,86,86,86,86,94],rh=22.5,left=2,sz=11.8)
    q.note(497,['深色起点是同一条 S0 的三次搜索均分。虚线表示从一条 skill 到三条的变化。第 9 次机会才出现第一个 Set score。',
              'Skill-S 对每条 skill 用三次实现的均分，SkillOpt 用训练器保存的实现。训练曲线用于看趋势，最终比较统一重新写程序。'],68,12.1)
def draws_page(q):
    q.start('Shared start','同一个起点，训练分数怎样拉开差距',
            '两边先共用 S0 的三次搜索。到了第 9 次，Skill-S 已经提出两条变体，SkillOpt 的三条训练线也已各有两次修改机会。')
    q.sub(129,'先看 seed 1 的 Simple 起点，同样三份程序，两种算法算出来的分不同')
    val=one(dat['training'],seed=91801,opportunities=9,start='simple',method='set')
    q.lines(152,[
        '只看一条 skill 的平均表现，先在每张图上把三份程序取平均，再对 24 张图取平均。结果为 '+f(val['shared_start'],3)+' 分。',
        '如果每张图都能从三份程序中选出最高分，再取平均，会得到 '+f(val['shared_best_of_three'],3)+' 分。这时 skill 的文字完全没变。',
        '因此只看到分数上升，还需要分清是 skill 变好了，还是同一条 skill 生成的程序本身就有差异。'],12.05,20)
    q.sub(228,'让 Skill-S 也只留一份程序来算训练分数，还会有差距吗')
    q.lines(250,[
        '在已经保留的三条 skill 中，每条各拿一份程序，共有 3 × 3 × 3 = 27 种拿法。每种算一个 Set score，再取平均。',
        '下表是三个 seed 的平均值。SkillOpt 每条训练线只留一份程序。这里没有重跑训练，也没有根据分数重新挑 skill。'],12.0,19)
    rows=[]
    for a in starts:
        for n in [9,36,189]:
            def score(m,k):return avg(dat['training'],k,method=m,start=a,opportunities=n)
            normal=score('set','selection');one_draw=score('set','one_program_mean');other=score('opt','selection')
            rows.append([a.capitalize(),str(n),f(normal,3),f(one_draw,3),f(other,3),pts(one_draw-other)])
    q.tbl(284,['Start','机会','Skill-S 原分','Skill-S 每条一份','SkillOpt 原分','每条一份时的差值'],rows,
          [103,66,136,166,135,188],rh=24,sz=11.9,hs=11.5)
    q.note(475,['这里只改变对已留下的程序怎么算分。两边当初决定留下谁的过程仍然不同，SkillOpt 还会挑在 selection 上表现好的版本。',
                '真正比较学到的 skill，还是看相同规则下重新写程序、在 80 张新图上得到的分数。'],67,12.0)
    q.small(565,'这项计算用于解释训练图，是看到早期曲线后增加的检查。差值仍按 Skill-S 减 SkillOpt 计算。')
def token_curves(q):
    q.start('Token curves','花掉相同数量的 tokens 时，训练进展怎样',
            '沿用训练时留存的程序。上排看 selection 的 Set score，下排看同一批地图的 Gain。每次更新都可能上升或下降。')
    q.legend(L,124,[('Skill-S',teal),('SkillOpt',rust)])
    q.tx(R,124,'细线为每个 seed，粗线为三个 seed 的平均值',11.2,False,muted,'right')
    for col,a in enumerate(starts):
        traces={}
        for m in methods:
            for seed in range(91801,91804):
                v=[r for r in filter_(dat['training'],start=a,method=m,seed=seed) if int(r['opportunities'])<=189]
                v.sort(key=lambda r:int(r['opportunities']))
                assert len(v)==21
                assert all(int(x['tokens'])<=int(y['tokens'])for x,y in zip(v,v[1:]))
                traces[m,seed]={int(z['tokens']):z for z in v}
        lo=max(min(t)for t in traces.values());hi=min(max(t)for t in traces.values())
        assert hi>lo
        axis=sorted({lo,hi}|{k for t in traces.values()for k in t if lo<k<hi})
        ticks=[(u,f'{u/1e6:.1f}')for u in [lo+(hi-lo)*p/4 for p in range(5)]]
        def step(y):
            p=[(axis[0],y[0])]
            for j in range(1,len(y)):
                if y[j]!=y[j-1]:p.extend([(axis[j],y[j-1]),(axis[j],y[j])])
            if p[-1][0]!=hi:p.append((hi,y[-1]))
            return p
        for i,(metric,metric_label)in enumerate([('selection','Set score'),('selection_gain','Gain')]):
            lines=[]
            for m in methods:
                groups=[]
                for seed in range(91801,91804):
                    t=traces[m,seed]
                    y=[float(t[max(k for k in t if k<=v)][metric])for v in axis]
                    groups.append(y)
                    lines.append(dict(points=step(y),color=colors[m],alpha=.25,thick=.85,dots=False))
                mean=[fmean(z)for z in zip(*groups,strict=True)]
                lines.append(dict(points=step(mean),color=colors[m],thick=2,dots=False))
            draw_panel(q,L+410*col,144+i*170,381,151,a.capitalize()+'   /   '+metric_label,
                       sorted(lines,key=lambda it:it.get('alpha',1)),ticks)
    q.mid(W/2,486,'Training tokens  (millions)',11.6,True)
    q.lines(513,[
        '每满 9 次评估机会保存一组结果。在给定的 token 预算内，每条线取最近一次已完成的记录。水平线表示这期间没有新的分数。',
        '只展示 189 次之内六条线都有记录的预算范围。横轴从最后一个起步点开始，到最早一个结束点为止。两种起点的范围可能不同。',
        '这页描述训练进度。正式按 tokens 对齐的 test 比较，只用 seed 2 和 3，按实际花费给成本较低的一方追加训练。'],11.85,21)
def depth(q):
    q.start('Inner loop','写到 H20，实际留下了哪一稿','只统计 189 次预算内真正完成的搜索。H20 表示第 20 稿。最后留下的一稿可能来自任何一步。下图用 28 张 design 地图打分。')
    q.legend(L,124,[('Raw draft',rust),('Retained draft',teal)])
    q.tx(R,124,'两种方法分别求均值，再给方法和 seed 相同权重',11.2,False,muted,'right')
    cells=[]
    for i,a in enumerate(starts):
        for j,fam in enumerate(families):
            z=filter_(dat['depths'],start=a,family=fam)
            ss=[]
            for k,col in [('mean_raw',rust),('mean_selected',teal)]:
                pts_=[(n,avg(z,k,draft=n))for n in range(1,21)]
                ss.append(dict(color=col,points=pts_))
            draw_panel(q,L+j*410,143+i*148,381,132,a.capitalize()+'   /   '+fam.upper(),ss,[(n,str(n))for n in [1,5,10,15,20]],small=True)
            count=agg(z,'chosen_by_end')
            assert count==agg(z,'n',draft=1)
            after2=sum(int(r['chosen_by_end'])for r in z if int(r['draft'])>2)
            after10=sum(int(r['chosen_by_end'])for r in z if int(r['draft'])>10)
            cells.append([a.capitalize(),fam.upper(),str(count),pn(after2/count),pn(after10/count),f(avg(z,'mean_selected',draft=2)),f(avg(z,'mean_selected',draft=20))])
    q.tbl(432,['Start','Task','Searches','H3 至 H20','H11 至 H20','留到 H2','留到 H20'],cells,[118,105,109,126,126,105,105],rh=21.8,left=2,sz=11.3,hs=11.2)
    q.small(562,'百分比表示最终选中稿件的来源。最后两列是按当时已有稿件选出的分数。它们不能直接告诉我们，把训练缩短到两稿后 test 会怎样。')


def label_budget(b):return '189 次'if b=='equal'else '按 tokens'
def seed_column(b):return '1, 2, 3' if b=='equal'else '2, 3'
def word(gap):
    return '持平' if abs(gap)<.0005 else ('高 'if gap>0 else '低 ')+f(abs(gap),3)
def wins(a,b,k='set',penalty=-100):
    y=cmp(a,b,k,penalty=penalty)
    return f"{y['wins']} / {y['ties']} / {y['losses']}"
def overview(q):
    ok=all(float(r['gap'])<=.03 for r in budgetfiles.values())
    comment='按 tokens 的 4 对都在目标的 3% 以内。' if ok else '有的 token 差距超过 3%，请先看预算页的实际差距。'
    q.start('Main result','Skill-S 和 SkillOpt 在两种预算下的表现',
         '只比较 TSP 和 CVRP。每个 seed 从同一份初始 skill 出发，训练后各交三条。最后在相同的 80 张新地图上重新评估。')
    q.sub(130,'每张地图都能选一条最合适的 skill 时，哪边的平均分更高')
    rows=[];marks={}
    for b in budgets:
        for a in starts:
            S,O,g=vv(a,b)
            rows.append([label_budget(b),a.capitalize(),seed_column(b),f(S,3),f(O,3),pts(g),wins(a,b)])
            marks[(len(rows)-1,5)]=sign(g)
    q.tbl(143,['Budget','Start','Seeds','Skill-S','SkillOpt','差值','胜 / 平 / 负'],rows,[117,111,91,113,113,102,147],rh=25.6,sz=12.4,left=3,marks=marks)
    q.small(291,'表中为 Set score，越高越好。差值 = Skill-S 减 SkillOpt。胜、平、负按训练 seed 计，不按地图数计。')
    q.sub(327,'允许按地图换 skill，能多拿多少分')
    rows=[];marks={}
    for b in budgets:
        for a in starts:
            S,O,g=vv(a,b,'gain')
            rows.append([label_budget(b),a.capitalize(),f(S,3),f(O,3),pts(g),wins(a,b,'gain')])
            marks[(len(rows)-1,4)]=sign(g)
    q.tbl(341,['Budget','Start','Skill-S Gain','SkillOpt Gain','差值','胜 / 平 / 负'],rows,[117,126,143,145,105,158],rh=24.5,sz=12.4,left=2,marks=marks)
    q.small(486,'Gain = Set score 减 Fixed。Fixed 允许给 TSP 和 CVRP 各挑一条最好的 skill，但同一个问题的 40 张地图始终用这一条。')
    line1='189 次评估下，Skill-S 的平均 Set score 在 Simple 起点比 SkillOpt '+word(vv('simple','equal')[2])+'，Detailed 起点'+word(vv('detailed','equal')[2])+'。'
    q.note(505,[line1,comment+' 目前最多有 3 个配对 seed。结果只说明这批地图上的表现。'],62,12.15)
def paired_rows(q):
    q.start('Paired results','逐个 seed 对比，差距来自哪里','两种方法都在同一张地图上先对每条 skill 的三次实现求平均，再取三条均分中的最高分。表中每行是一对训练。')
    rows=[];marks={}
    for b in budgets:
        for a in starts:
            for seed in range(91801+(b=='tokens'),91804):
                def get(m,family,k='set'):
                    return num(dat['scores'],k,start=a,method=m,seed=seed,comparison=b,family=family,penalty=-100)
                vals=[get(m,'all')for m in methods]
                delta=[get('set',t)-get('opt',t) for t in ('all','tsp','cvrp')]
                gain=get('set','all','gain')-get('opt','all','gain')
                rows.append([label_budget(b),a.capitalize(),str(seed-91800),*[f(v,3)for v in vals],*[pts(v)for v in delta],pts(gain)])
                for j,v in enumerate([*delta,gain],5):marks[len(rows)-1,j]=sign(v)
    q.tbl(116,['Budget','Start','Seed','Skill-S','SkillOpt','总分差','TSP 差','CVRP 差','Gain 差'],rows,
        [98,95,61,87,87,91,91,96,88],rh=24,sz=11.6,hs=11.2,left=2,marks=marks)
    q.lines(404,['所有差值都按 Skill-S 减 SkillOpt 计算。绿色正数表示 Skill-S 领先，橙色负数表示 SkillOpt 领先。总分差是两个问题分差的平均值。',
                  '每个 seed 都用同一批地图，但重新进行训练和程序生成。因此可以观察换 seed 后结果是否变动。地图只算 80 张。'],12.15,20)
    q.sub(455,'6.86 分有多大')
    q.lines(476,['两种问题的参考分都是 0。TSP 去最近的未访问城市。CVRP 去最近的可行客户，剩余容量不够服务任何客户时回 depot。',
                  '单张图得分 = 100 × (参考路线长度 / 程序路线长度 − 1)。例如参考路线长 110，程序路线长 100，就得 10 分。',
                  '以 seed 1 的 Simple 起点为例。训练到 72 次时，Skill-S 在 12 张 TSP 和 12 张 CVRP 的 selection 分别为 5.72 和 7.99。',
                  '总分为 6.86。把选中 skill 的每份程序先算出路线缩短比例，再取平均，得到 5.71%。这与到最优解的差距是两件事。'],12.0,18.7)
    q.small(565,'Seed 1、2、3 的实际编号分别是 91801、91802、91803。按 tokens 比较时，seed 1 只帮助估计花费，始终没有追加训练。')
def check_scores(q):
    q.start('Complementarity','换一个程序实现，互补收益还在吗','Set 看过 test 成绩才能选出每张图的赢家。Held 检查 agent 重写代码后能否重复这个优势。Blind 在看到 test 分数前就选好。')
    q.lines(132,[
        'Set    对每张地图，先给每条 skill 的三次搜索结果取平均，再选三条中最高的分数。这是事后能选到的表现。',
        'Held    用其中两次在这张图上选 skill，用另一次打分。轮流留出三次。Held Gain 也用同样流程计算固定一条时的分数。',
        'Blind    用 selection 的 12 张图挑一条 skill 做整个问题的 40 张 test 图。它只按问题选，不会给每张图单独挑一条。'],12.1,20)
    rows=[]
    for b in budgets:
        for a in starts:
            for m in methods:
                z=filter_(dat['scores'],comparison=b,method=m,start=a,penalty=-100,family='all')
                rows.append([label_budget(b),a.capitalize(),names[m],*[f(avg(z,k),3)for k in ('fixed','set','gain','held_set','held_gain','blind')]])
    q.tbl(198,['Budget','Start','Method','Fixed','Set','Gain','Held Set','Held Gain','Blind'],rows,
          [96,94,97,82,78,78,96,98,75],rh=25,sz=11.5,hs=11,left=3)
    q.small(446,'相同分数按并列选项的平均结果计。Held 仍然用到了同一张地图的历史成绩，因此不能把它当成完全未知地图上的选择能力。')
    q.sub(480,'把三列分开看')
    q.lines(503,[
        'Set 高，说明最终能找到好路线。Gain 大，说明换 skill 比每个问题固定用一条更有帮助。单条表现弱时，Gain 也可能被放大。',
        '若 Held Gain 接近 0 或为负，要考虑是程序实现的随机性造成了赢家变化。只有三次实现，这项检查也有波动。',
        'Blind 的规则很简单。如果目标是让 agent 在新地图上提前挑出合适的 skill，还需要单独验证按地图选择的方法。'],12.0,20)
def sensitivity(q):
    q.start('Failure checks','如果失败改计 0 分，结果会变多少','主分析把无效动作、程序错误和超时记为 −100。这里保留训练、入选 skill 和程序，只把失败的 test 结果改计 0 分。')
    rows=[];marks={}
    for b in budgets:
        for a in starts:
            for m in methods:
                filt=dict(comparison=b,start=a,method=m,family='all')
                den=720*N[b];v=filter_(dat['scores'],**filt,penalty=-100);v0=filter_(dat['scores'],**filt,penalty=0)
                n=agg(v,'failures')
                rr=[label_budget(b),a.capitalize(),names[m],f'{n:,} / {den:,}',*[f(avg(t,k),3)for k in ('set','gain')for t in [v,v0]]]
                rows.append(rr)
    q.tbl(121,['Budget','Start','Method','失败 / 总次数','Set −100','Set 0','Gain −100','Gain 0'],rows,
          [93,93,94,139,101,84,104,86],rh=24,sz=11.3,hs=11.05,left=3)
    q.lines(360,[
        '每一组都有 3 条 skill。每条有 3 份实现，在 80 张地图上共得到 720 个结果。表中把同一行所有 seed 的失败次数相加。',
        '失败记 0 等同于和参考程序打平。一个能运行但绕了远路的程序可能得负分，所以这只是一项敏感性检查。'],12.05,20)
    q.sub(418,'只看总分差，换罚分后是否改变方向')
    z=[];marks={}
    for a in starts:
        v=[vv(a,b,penalty=p)[2]for b in budgets for p in (-100,0)]
        for j,n in enumerate(v,1):marks[len(z),j]=sign(n)
        z.append([a.capitalize(),*[pts(m)for m in v]])
    q.tbl(432,['Start','189 次，−100','189 次，0','按 tokens，−100','按 tokens，0'],z,[140,150,150,184,170],rh=25,sz=12,marks=marks)
    q.small(533,'每批最多 8 张地图共用 12 秒运行上限。若一批超时，整批记作失败。训练里两种方法始终按 −100 选择程序。')
    q.small(555,'CityU 返回限流或断线时，先重试再继续。网络错误与解题失败分开记录。')


def cost_page(q):
    q.start('Budget','同样的评估次数，实际会用掉多少 tokens','训练花费包括每次写 skill、修改 skill、写程序的输入与输出。两边共同使用的初始搜索分别计入各自预算。Test 不参与对齐。')
    q.sub(128,'固定 189 次机会   /   每行合计三个 seed')
    rows=[]
    def field(z,x):return f'{agg(z,x):,}'
    for a in starts:
        for m in methods:
            v=filter_(dat['budgets'],comparison='equal',start=a,method=m)
            rows.append([a.capitalize(),names[m],f"{agg(v,'actual')} / 567",field(v,'writer_calls'),field(v,'inner_calls'),
                     field(v,'tokens'),field(v,'test_tokens')])
    q.tbl(141,['Start','Method','实际 / 机会','改 skill 调用','写程序调用','Train tokens','Test tokens'],rows,
          [100,105,103,110,111,140,125],rh=23,sz=11.6,hs=11.05,left=2)
    q.small(276,'命中已有记录时可以沿用成绩。机会仍扣除一次，程序生成次数会少一些。每条 skill 的测试都独立写三组程序，不沿用训练成绩。')
    q.sub(309,'按训练 tokens 比较   /   只在 seeds 2 和 3 追加')
    rows=[]
    for a in starts:
        for i in (2,3):
            y=budgetfiles[a,i]
            b=[one(dat['budgets'],comparison='tokens',seed=91800+i,start=a,method=m) for m in methods]
            counts=[o['opportunities'] for o in b]
            extra='无' if counts==['189','189']else names[y['observed']]
            rows.append([a.capitalize(),str(i),extra,*[f"{w} / {int(o['tokens']):,}" for w,o in zip(counts,b)],pn(y['gap'])])
    q.tbl(323,['Start','Seed','追加给','Skill-S   次数 / tokens','SkillOpt   次数 / tokens','差距'],rows,
          [112,73,112,205,205,87],rh=23,sz=11.6,hs=11.1,left=3)
    q.lines(461,[
        '先保存两边各 189 次的结果。只给实际花费较少的一方每次增加 9 个机会。目标是在较高一方的 3% 以内，或刚好跨过它。',
        '若跨过，在相邻两次中只按 token 差距选较近的一次。这里的差距是两边 token 差的绝对值，除以原先较高的花费。'],12.05,20)
    paid=agg(dat['receipts'],'tokens')
    preview=sum(int(row['tokens'])for v in quickdata.values()for row in v['paid'])
    q.note(502,[f'按 model 返回的实际记录去重，主实验合计 {paid:,} tokens。另有早期检查的测试 {preview:,} tokens。',
             '同一份模型输出如果用于两次对比，实际只收录一份回执。因此不要把本页两个表的数字相加。'],63,12.1)
def limits_page(q):
    q.start('Interpretation','哪些结论可以从这次实验得到','模型为 CityU DeepSeek V4 Flash FP8。两边都调用同一个程序生成 agent。搜索过程和用于生成 skill 的文本会有差别。')
    q.sub(126,'两边用相同的起点和任务说明')
    q.lines(148,[
        'Simple 共 461 个字符。先选眼前代价低的可行动作。若代价接近，给以后保留更多选择。Detailed 共 2,017 个字符，包含伪代码。',
        'Detailed 建议模拟走完整条路线，只执行第一步。CVRP 途中可见客户有限，建议选最近的可行客户。两个优化器都没有额外解题提示。',
        'SkillOpt 用 Microsoft 训练器，保留 fast update、slow update 和 meta-skill。189 次机会与 21 个 epochs 属于这次配对设计。'],11.8,19)
    q.sub(216,'整份 skill 的上限相同，单次回复的限制不同')
    q.lines(237,[
        '两边均允许 24,000 个字符。Skill-S 一次重写整份，最多输出 2,400 tokens。SkillOpt 分步编辑，每步取原设置和 8,000 的较小值。',
        '以下统计 189 次内三个 seed 的合计。分子是回复长度触顶的次数，分母是该类调用总次数。两边写程序每稿均为 2,200 tokens 上限。'],11.85,18)
    tab=[]
    for a in starts:
        for m in methods:
            z=filter_(dat['budgets'],start=a,method=m,comparison='equal')
            def cap(k):return f"{agg(z,k+'_length'):,} / {agg(z,k+'_calls'):,}"
            chars=avg(dat['training'],'mean_characters',start=a,method=m,opportunities=189)
            tab.append([a.capitalize(),names[m],f'{chars:,.0f}',cap('writer'),cap('inner')])
            if m=='set':
                assert agg(z,'writer_length')==len(filter_(dat['origins'],start=a,finish='length'))
    q.tbl(267,['Start','Method','最终 skill 平均字符数','改 skill 时触顶','写程序时触顶'],tab,[113,113,202,178,188],rh=21.7,sz=11.6,hs=11.5,left=2)
    kept=len(filter_(dat['origins'],finish='length',final='True'))
    q.small(398,f'189 次后 Skill-S 入选的 18 个位置中，{kept} 个对应的提案触及上限。触顶可能打断内容，单凭记录无法判断这对成绩的影响。')
    q.sub(429,'数据能支持多大的结论')
    q.lines(450,[
        '所有正式结果共用 80 张 test 地图。按 tokens 追加的两对 seed 可能沿用相同的 checkpoint，不能算作另一次独立胜利。',
        '曲线变平说明在这段预算内进展放缓。三个 seed 还不足以判断换地图、换模型或继续训练后，差距会不会保持。',
        '没有逐一关掉 operator 或 knowledge transfer。因此差距只能归到整套方法。隔离的 CPython-WASI 对程序有批次超时限制。'],11.85,18.8)
    q.link(L,526,'Microsoft SkillOpt  /  code revision 1729976','https://github.com/microsoft/SkillOpt/tree/1729976294d07511131d391063da5fce22353d60')
    q.small(554,'数据包附每张地图的成绩、最终 skills 和 token 回执统计。解压运行 python3 verify_tables.py 可以从逐题记录重新算分。')
def make():
    global dat,quickdata,budgetfiles
    import quick_report as quick
    dat={k:load(k)for k in ('scores','budgets','contrasts','depths','training','receipts','origins','instances','starters','specialists')}
    quickdata=quick.read_preview()
    budgetfiles={(a,i):json.loads((ROOT/f'runs/{91800+i}'/a/'match.json').read_text())for i in (2,3)for a in starts}
    assert len(dat['scores'])==120 and len(dat['budgets'])==20
    q=RoutingDoc()
    overview(q);plan(q);selection(q);paired_rows(q);check_scores(q)
    curves(q);draws_page(q);token_curves(q);depth(q);cost_page(q);sensitivity(q)
    example_page(q,quickdata);limits_page(q)
    q.finalize(DEST)


def example_page(q,quickdata):
    from specialists import early_example
    points,label,x=early_example()
    q.start('Case study','一条 TSP 平均分最低的 skill，为什么值得留下','这是先做的 36 次检查。只看 seed 1 的 Simple 起点，使用另外 40 张 TSP 和 40 张 CVRP 地图。这里用 TSP 举例。')
    q.sub(126,'在 '+label+' 上，哪怕 s009 用自己三份代码中最差的一份，也能赢')
    rows=[]
    for u,v in zip(points,x):
        rows.append([u['label'],*[f(z,3)for z in v],f(u['mean'],3),str(u['all_combinations_clean'])+' / 40',f(u['change'],3)])
    q.tbl(141,['Skill','第 1 次','第 2 次','第 3 次','TSP 平均','稳定胜出','移除后损失'],rows,
          [91,97,97,97,126,137,149],highlight=(1,),rh=24.8,sz=12.1)
    q.lines(262,[
        '这里的稳定胜出要求三份实现里的最低分，仍超过另两条 skill 全部六份实现的最高分。只看九份程序都有效的地图。',
        's009 平均分为 −0.903，在 10 张图上稳定胜出。删掉它，让每张图改从另外两条里选，TSP Set score 会下降 1.112 分。'],12.15,20)
    q.sub(315,'到 189 次，平均分最低的 skill 还有没有这样的贡献')
    rows=[]
    for a in starts:
        for m in methods:
            arr=[]
            for seed in range(91801,91804):
                cases=filter_(dat['specialists'],seed=seed,comparison='equal',start=a,method=m,family='tsp')
                assert len(cases)==3
                bottom=min(float(u['mean'])for u in cases)
                tied=[u for u in cases if float(u['mean'])<=bottom+1e-9]
                arr.append((avg(tied,'all_combinations_clean'),avg(tied,'change')))
            rows.append([a.capitalize(),names[m],*[f(n,1).removesuffix('.0')for n,_ in arr],f(fmean(z for _,z in arr),3)])
    q.tbl(329,['Start','Method','Seed 1 张数','Seed 2 张数','Seed 3 张数','移除后平均损失'],rows,
          [110,110,123,123,123,205],rh=23,sz=11.7,left=2)
    q.small(465,'每个 seed 都重新找平均分最低的一条，不要求仍然叫 s009。若并列则对并列者取均值。这是看到早期现象后才加的分析。')
    q.lines(497,['早期 36 次检查的 Set score    Simple 为 Skill-S 5.283、SkillOpt 3.123。Detailed 为 Skill-S 12.948、SkillOpt 13.778。',
                  '早期的 Simple 起点，Held Gain 分别为 +2.162 和 −1.210。Detailed 起点的两种 Gain 都接近 0.1。',
                  '早期和正式检查的地图不同。不能把两次分数直接相减，当作多训练 153 次的效果。'],11.9,20)
if __name__=='__main__': make()
