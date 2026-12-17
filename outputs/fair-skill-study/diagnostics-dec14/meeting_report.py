"""Reader-first summary of the four meeting questions. Publish only after all checks complete."""
from pathlib import Path
import statistics as st, json,sys,math,io,shutil,re
from statistics import fmean as avg
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from pypdf import PdfReader
D=Path(__file__).resolve().parent
root=D.parents[2]
out=root/'output/pdf/Skill-S-diagnostics.pdf'
dry='--preview' in sys.argv
if dry:out=root/'tmp/pdfs/diag/followup.pdf'
assert shutil.disk_usage(D).free>40.25*2**30
def read(s):return json.loads((D/s).read_text())
p=read('pilot_scores.json'); summary=read('outer_summary.json');u=read('usage_report.json')
train=read('train_curve.json');tr=read('trained20/result.json'); context=read('revision-context/summary.json')['summary']
agg=summary['aggregates'];cells=summary['cells']
if not dry:
    assert summary['complete']==summary['planned']==54 and not summary['errors']
    assert u['unassigned']['calls']==0 and not u['notes']
    assert all(q['train_status']in ('complete','not_applicable') and q['readout_status']=='complete'for q in u['rows'])
    assert len(read('cross-panels.json')['data'])==81
seeds=('91501','91502','91503')
arms=('set','opt','evo','trace')
names=dict(set='Skill-S',opt='SkillOpt',evo='EvoSkill',trace='Trace2Skill')
def m(k,f='set',what='mean'):
    t=agg.get(k,{})
    return t[what][f] if t.get('n')==3 else float('nan')
def fmt(x,d=2):return f'{x:.{d}f}'if math.isfinite(x) else '…'
def delta(x,d=2):return f'{x:+.{d}f}'if math.isfinite(x) else '…'
def ll(s,k):
    row=cells[k][s]
    return row['set'] if row['status']=='complete' else float('nan')
def ss(i):return 'simple-'+str(i)+'-3-set'
def par(k,n):
    return avg(r[str(n)]['kept'][k] for r in tr.values())
def on_pilot(n):return avg(r['overall']['curve'][n-1]['selection']['mean'] for r in p['arms'].values())
a36=m(ss(36));a72=m(ss(72))
s1=m('minimal-36-3-set');s3=m('A-strict-36-3-set')
W,H=900,616
L=44;R=856;A=812
colors=['#102D40','#506671','#007364','#B54B21','#E3F3EE','#F2F6F7','#D7E2E5','#FFFFFF','#3C5B9C']
ink,muted,teal,red,mint,tint,rule,white,blue=colors
for face,path in [('r','Arial'),('b','Arial Bold')]:
    pm.registerFont(TTFont(face,'/System/Library/Fonts/Supplemental/'+path+'.ttf'))
for face,path in [('c','Light'),('h','Medium')]:
    pm.registerFont(TTFont(face,'/System/Library/Fonts/STHeiti '+path+'.ttc',subfontIndex=1))
buf=io.BytesIO();pdf=Canvas(buf,pagesize=(W,H),invariant=1,pageCompression=1)
pdf.setTitle('Skill-S | Four experiment questions | 14 December follow-up')
pdf.setAuthor('Skill-S')
page=0
def rect(x,y,w,h,color):
    pdf.setFillColor(HexColor(color));pdf.rect(x,H-y-h,w,h,fill=1,stroke=0)
def line(x,y,u,v,col=rule,w=1):
    pdf.setStrokeColor(HexColor(col));pdf.setLineWidth(w);pdf.setLineCap(1);pdf.line(x,H-y,u,H-v)
def runs(txt,b):
    for t in re.findall('[\x00-\x7f]+|[^\x00-\x7f]+',str(txt)):
        yield (('b'if b else'r')if ord(t[0])<=127 else('h'if b else'c')),t
def size(txt,sz,b):
    return sum(pm.stringWidth(t,f,sz)for f,t in runs(txt,b))
def txt(x,y,s,sz=14,b=False,col=ink,where='l',mx=None):
    width=size(s,sz,b)
    if mx and width>mx:
        sz*=mx/width
        assert sz>10.1,(page,s,width,mx,sz)
        width=size(s,sz,b)
    x-=width*{'l':0,'c':.5,'r':1}[where]
    assert x>=10 and x+width<=W-10 and 0<y<H,(page,x,y,s)
    pdf.setFillColor(HexColor(col))
    for face,t in runs(s,b):
        pdf.setFont(face,sz);pdf.drawString(x,H-y,t)
        x+=pm.stringWidth(t,face,sz)
def para(x,y,w,s,sz=14,lead=22,col=ink,limit=3):
    word=re.findall(r'[A-Za-z0-9−—+_%×.=/,–\-]+|.',s)
    row='';lines=[]
    for tok in word:
        if size(row+tok,sz,False)>w and row:
            if tok==' ':
                lines.append(row.rstrip());row='';continue
            if tok in '。！？，、）：“”' and len(row)>2:
                unit=re.search(r'(?:[a-zA-Z0-9.−+]+|.)$',row).group()
                lines.append(row[:-len(unit)].rstrip());row=unit
            else:lines.append(row.rstrip());row=''
        row+=tok if row else tok.lstrip()
    if row:lines.append(row)
    assert len(lines)<=limit,(page,y,lines)
    for i,t in enumerate(lines):txt(x,y+i*lead,t,sz,False,col)
    return y+(len(lines)-1)*lead
def head(key,title,sub):
    global page
    if page:pdf.showPage()
    page+=1
    pdf.bookmarkPage('p'+str(page));pdf.addOutlineEntry(key+'   '+title,'p'+str(page))
    rect(L,26,26,4,teal)
    txt(L+37,32,'SKILL-S    /    '+key,11.5,True,teal)
    txt(R,32,'14–15 DEC 2026    /    MEETING FOLLOW-UP',10.5,True,muted,'r')
    txt(L,76,title,26,True,ink,mx=A)
    txt(L,107,sub,14,False,muted,mx=A)
    line(L,576,R,576)
    txt(L,597,'Skill-S     /     TSP, CVRP, online bin packing',11,False,muted)
    txt(R,597,f'{page:02}   /   13',11,True,muted,'r')
def table(y,h,rows,ww,highlight=(),dy=31,sz=13.5):
    assert sum(ww)==812,ww
    for i,row in enumerate([h]+rows):
        mark=i-1 in highlight
        rect(L,y,A,dy,ink if i==0 else mint if mark else tint if i%2==1 else white)
        x=L
        for j,(t,w)in enumerate(zip(row,ww,strict=True)):
            txt(x+11 if j==0 else x+w-11,y+dy/2+4.6,t,sz if i else min(sz,12.5),not i or mark or j==0,
                white if not i else teal if mark else ink,'l' if j==0 else 'r',w-21)
            x+=w
        y+=dy
    line(L,y,R,y)
    return y
def callout(y,h,label,body):
    rect(L,y,A,h,mint);rect(L,y,4,h,teal)
    txt(L+17,y+25,label,15,True,teal,mx=A-35)
    last=para(L+17,y+49,A-34,body,13.5,20)
    assert last+8<=y+h,(page,last,h)
def topic(y,t):txt(L,y,t,16,True)
def plot(x,y,w,h,lines,lo,hi,ticks,xticks,label):
    x+=34;w-=50
    n=len(lines[0][1])
    X=lambda i:x+w*i/(n-1)
    Y=lambda v:y+h*(hi-v)/(hi-lo)
    for v in ticks:
        line(x,Y(v),x+w,Y(v),'#A0B7BB' if v==0 else rule,.85)
        txt(x-10,Y(v)+4,v,11,False,muted,'r')
    for i in xticks:txt(X(i),y+h+19,label(i),11.5,False,muted,'c')
    for color,vs in lines:
        assert min(vs)>=lo and max(vs)<=hi
        for i in range(n-1):line(X(i),Y(vs[i]),X(i+1),Y(vs[i+1]),color,3.2 if color==ink else 1.7)
        for i,v in enumerate(vs):
            pdf.setFillColor(HexColor(color));pdf.circle(X(i),H-Y(v),2.65,fill=1,stroke=0)
def legend(x,y,t,col):
    line(x,y-4,x+22,y-4,col,2.6);txt(x+31,y,t,12.5,True,col)
def section(y,num,t,answer,pages):
    line(L,y,R,y)
    txt(L,y+27,'0'+str(num),16,True,teal)
    txt(88,y+27,t,16,True)
    txt(R,y+27,pages,12.5,True,muted,'r')
    txt(88,y+53,answer,13.5,False,ink,mx=745)
# 1
head('READ THIS FIRST','Skill-S 的四个实验','先看前 8 页。后面可查每轮训练、每个 seed 的成绩和 token 用量。分数越高越好，0 分代表与参考算法持平。')
section(137,1,'Inner search 到底要写几稿？','两稿有时就够了，有时第十稿后还有进步。建议每轮保存最好的一稿。最后写的程序可能更差。','第 2–3 页')
section(213,2,'同一条 skill 评估多次，分数会变吗？','会。详细版 B 在 TSP 上重复 24 次，最低 1.48 分，最高 14.63 分。把规则写清后，24 次都得 9.29 分。','第 4 页')
section(289,3,'给更多训练机会，Skill-S 能找到更好的 set 吗？',f'从 simple 开始，把预算从 36 次加到 72 次，set score 从 {fmt(a36,3)} 升至 {fmt(a72,3)}。但换一份代码重做，互补优势没有保持住。','第 5–7 页')
section(365,4,'如果初始 skill 只给目标，结果会怎样？',f'只给目标时，Skill-S 得 {fmt(s1,3)}，低于不训练的 1.092。给详细规则时得 {fmt(s3,3)}，大部分分数在训练前就有了。','第 8 页')
callout(459,96,'现在能说 Skill-S 稳定超过 SkillOpt 吗？','还不能。给两边各 72 次机会，Skill-S 的平均分更高，但三个 seed 只赢了一次。程序失败时换成参考算法接手，平均分的排名也反过来了。第 11–12 页有具体成绩。')
# 2
head('EXPERIMENT 1    /    INNER SEARCH','为什么写了 20 稿，图上却是一条直线？','Skill 是写算法的建议。Heuristic 是 agent 根据建议写出的 Python 函数。Inner search 固定 skill，只改这个函数。')
para(L,145,A,'固定一条 skill。Agent 写第一稿 H1，程序在 28 道 design 题上打分。再把 skill、H1 和这 28 个分数交给 agent，让它写 H2。这样一直改到 H20。每次改上一稿，同时保存迄今最好的一稿。')
topic(216,'一个真实例子   /   TSP，详细版 A，seed 91403')
z=read('pilot/91403/A-strict/tsp.json')
cur=[avg(t['design'])for t in z];kept=[cur[t['kept']-1]for t in z]
legend(L,248,'当轮新稿',red);legend(197,248,'一直保留的 H1',teal)
txt(R,248,'28 张地图的平均分，越高越好',12.5,False,muted,'r')
plot(L,272,A,118,[(teal,kept),(red,cur)],0,12,[0,4,8,12],[0,4,9,14,15,16,19],lambda i:f'H{i+1}')
txt(75,287,'H1–H16   9.23',12.5,True,red);txt(R-8,360,'H17–H20   1.36',12.5,True,red,'r')
para(L,446,A,'H16 模拟余下路线时，每一步都选最近的城市。H17 多考虑了一步，结果 28 张图里有 24 张变差。在 H20 里去掉 H17 加入的那一项，平均分就从 1.36 回到 9.23。另 12 张图也有 11 张改善。',13.5,20)
callout(493,68,'为什么旧图会平？','这个例子里，H1 一直是保留稿。只画保留稿就会得到一条直线，H17 的下降也会被遮住。')
# 3
head('EXPERIMENT 1    /    SEARCH DEPTH','多写几稿，最后交出的程序有进步吗？','比较的是到这一稿为止能交出的最好程序。先按出错题数少来选，再比 28 道 design 题的平均分，平手保留较早的一稿。')
topic(146,'第一步   /   固定六种 skill 文本，比较 90 次搜索的均分')
para(L,173,A,'每种起点在三个问题上各搜 5 次，再用另 12 道题评分。从 H2 到 H20，minimal 从 −8.07 升至 0.79，simple 从 −13.61 升至 −6.98。详细版 A 和 B 各有严格和灵活两种写法，其中三种均分没变。',13.5,20)
rounds=(2,5,10,20)
table(213,['写到哪一稿就停','H2','H5','H10','H20'],[['保留稿的平均分',*[fmt(on_pilot(n))for n in rounds]]],[228,146,146,146,146],(0,))
topic(312,'第二步   /   换成 Skill-S 训练出来的 skills 再试')
para(L,340,A,'从 simple 开始，训练 5 代后留下 3 条 skills。共 3 个训练 seed，每条 skill 在每个问题上重新搜索 3 次。这样得到 81 条搜索记录。每个问题用另外 40 道新题评分。',13.5,20)
table(379,['这 81 条搜索的平均分','H2','H5','H10','H20'],
      [['当轮新稿',*[fmt(avg(v[str(n)]['raw']['single_draw']for v in tr.values()))for n in rounds]],
       ['保留稿',*[fmt(par('single_draw',n))for n in rounds]]],[228,146,146,146,146],(1,),29)
callout(481,81,'两稿不一定够，二十稿也未必划算','第二步的保留稿有 36 次改善、41 次持平、4 次变差。合起来按第 5 页的规则算，set score 从 −0.725 升到 2.271。两张表用了不同的 skills 和题目，只在各表内部比较。')
# 4
head('EXPERIMENT 2    /    NOISE','同一条 skill 重做 24 次，能拿到同样的分数吗？','详细版 B 要求先模拟剩下的路线，第一段距离算两倍。我们观察 agent 根据同样的规则写出的程序，得分相差多少。')
para(L,143,A,'固定代码重跑 18 组，680 个有效分数和 40 个失败结果全部重现。再固定详细版 B，让 agent 从头写 24 次。每次写两稿，用 28 道题选一稿，再用相同的 12 道题算平均分。',13.5,20)
cl=read('clarify-result.json');ac=read('decision-clarity.json')
probs=[('tsp','TSP'),('cvrp','CVRP'),('bp','Bin packing')]
table(193,['问题','原最低分','原最高分','原平均分','写清后平均','原 SD','写清后 SD'],
      [[title,*[fmt(cl[f]['old'][k])for k in ['worst','best','mean']],fmt(cl[f]['clear']['mean']),fmt(cl[f]['old']['sd']),fmt(cl[f]['clear']['sd'])]for f,title in probs],
      [148,105,105,105,123,113,113],(0,),31)
txt(L,342,'SD 是 24 次成绩的标准差。越接近 0，说明每次越接近。上述 24 组配对实验保留的程序都能运行。',12.5,False,muted)
topic(386,'只看 TSP，差别从哪里来？')
para(L,416,A,'新版明确了几条操作规则。其中一条要求在 TSP 每选下一座城市前，都重新模拟剩下的路线。我们逐步核对了 12 张地图。完全按预期行动的次数从 18 / 24 增至 24 / 24。',13.5,20)
callout(476,86,'更稳定，不保证每次都更好','原版有一次得了 14.63 分，写清后这次高分也消失了。另一组 bin packing 对照中，24 次重写里完全按规则做的次数分别为 18 次（只写清规则）、14 次（加普通例子）、16 次（加针对性例子）。')
# 5
head('EXPERIMENT 3    /    MATCHED BUDGET','怎样给四种方法相同的训练机会？','每个 seed 的 36 和 72 次上限由我们设定。Skill-S 从第 5 代接着训练。SkillOpt 分别设为 4 和 8 个 epoch，训练节奏会变。')
topic(145,'先数清楚一次 evaluation 包含什么')
para(L,173,A,'Outer search 每轮改 skill。每次评一条 skill，TSP、CVRP、bin packing 各写两稿。每个问题用 28 道 design 题挑一稿，再做 12 道 selection 题帮助选 skill。这里用两稿，方便和旧实验比较。',13.5,20)
table(212,['训练方法','36 次机会怎么用','72 次机会怎么用'],
      [['Skill-S','初始 3 个位置 + 5 代 × 3，每个评 2 次','初始 3 个位置 + 11 代 × 3，每个评 2 次'],
       ['SkillOpt','3 条独立搜索，每条 12 次','3 条独立搜索，每条 24 次'],
       ['EvoSkill','3 条独立搜索，每条 12 次','3 条独立搜索，每条 24 次'],
       ['Trace2Skill','3 条搜索，每条收集 9 次、评估合并 3 次','3 条搜索，每条收集 18 次、评估合并 6 次']],
      [156,327,329],(0,),29,12.8)
topic(392,'用同一套题比较最后三个位置的 skills，允许文本重复')
para(L,420,A,'每个 seed 换 120 道新题，每个问题 40 道。各方法答相同的题。每条 skill 对每个问题独立搜索 3 次，每次仍写两稿。每道题先算每条 skill 三次的均分，再取最高的均分。120 道题取平均就是 set score。',13.5,20)
callout(478,84,'这是看过结果后选出的成绩，使用新题时不再修改 skill','如果三条 skill 在同一张图上的均分是 5、8、6，set 就记 8 分。这能检验有没有一条 skill 能补上弱项。还要另测 agent 能否在跑程序之前就选对。')
# 6
head('EXPERIMENT 3    /    RESULTS','预算翻倍后，谁的 set score 提高了？','都从同一条 simple skill 开始。36 次时 SkillOpt 最高，72 次时 EvoSkill 最高。Skill-S 的三个 seed 在预算翻倍后都进步了。')
def nums(k):return [fmt(m(k,f),3)for f in ('set','gain')]
table(138,['方法','36 次得分','72 次得分','得分变化','36 次 Gain','72 次 Gain'],
  [[names[b],fmt(m('simple-36-3-'+b),3),fmt(m('simple-72-3-'+b),3),delta(m('simple-72-3-'+b)-m('simple-36-3-'+b),3),
  fmt(m('simple-36-3-'+b,'gain'),3),fmt(m('simple-72-3-'+b,'gain'),3)]for b in arms],[168,126,126,126,133,133],(0,),32)
txt(L,320,'分数越高越好。0 表示与参考程序持平。路线题参考最近可行节点，bin packing 参考 Best Fit。',12.5,False,muted)
topic(360,'Gain 怎样反映互补性？')
para(L,389,A,'假设只看 TSP，固定用一条平均最好的 skill 能得 8 分。如果每张地图可以选最合适的一条，平均得到 9 分，那么 Gain 就是 1 分。三个问题分别算完，再取平均。',13.5,20)
para(L,439,A,'Skill-S 的 set score 提高了 2.425 分，但 Gain 从 0.963 降到 0.834。多训练后，固定一条 skill 的成绩也提高了。',13.5,19,muted)
callout(490,70,'和完全不训练相比，Skill-S 进步了多少？',f'不训练、重复使用 simple 起点的 set score 是 {fmt(m("simple-unchanged"),3)}。Skill-S 在 36 次时相对它变化了 {delta(a36-m("simple-unchanged"),3)} 分，72 次时变化了 {delta(a72-m("simple-unchanged"),3)} 分。')
# 7
head('EXPERIMENT 3    /    CHECKS','看起来有互补，重新写代码还管用吗？','72 次预算下，Skill-S 的 Gain 从 0.834 变成 −3.646。原来在某张图上赢过的 skill，重新写代码后可能失去优势。')
para(L,144,A,'用两次成绩做两种选择。一种每道题单独选 skill，另一种每个问题固定选一条。都用第三次成绩算分，前者减后者就是重做 Gain。轮流让每一次当第三次，再取平均。负数表示换 skill 反而吃亏。',13.5,20)
table(195,['方法','36 次原 Gain','36 次重做','72 次原 Gain','72 次重做'],
      [[names[b],*[fmt(m('simple-'+str(n)+'-3-'+b,k),3) for n in (36,72) for k in ('gain','held_gain')]]for b in arms],
      [180,158,158,158,158],(0,),30)
txt(L,370,'两种选择都提前看过同一题的两次成绩。真正的 blind selection 要在看到这道题的任何成绩前做选择。',12.5,False,muted)
topic(404,'三个位置都用同一条 skill，会有 Gain 吗？')
para(L,431,A,f'有。把未训练的 simple 放进三个位置，独立写代码，Gain 仍有 {fmt(m("simple-unchanged","gain"),3)}，重做后变成 {fmt(m("simple-unchanged","held_gain"),3)}。所以 Gain 为正，也可能只是碰巧有一次写得更好。',13.5,19)
callout(481,82,'另一组对照   /   把 36 次机会集中在一条搜索，最后一条 skill 放进三个位置','   ·   '.join(names[b]+'   '+fmt(m('simple-36-1-'+b),3)for b in arms[1:])+'。这里列的是新题的 set score。')
# 8
head('EXPERIMENT 4    /    STARTING SKILL','开始时就告诉 agent 怎么做，会影响结果吗？','每组都用同一条 skill 起步，训练预算 36 次。每行取三组均值。旧报告从三条详细 skills 开始，9.646 不能直接拿来比较。')
for j,(t,v)in enumerate([('Minimal','只给目标。要求写一个可行的 heuristic，具体方法交给 agent。'),('Simple','给一条通用经验。先选眼前成本低的动作，差不多时多留一些余地。'),('Detailed A','给出具体规则和伪代码。例如在 TSP 上，试走每个候选城市，再模拟走完余下路线。')]):
    txt(L,146+j*34,t,14.5,True,teal)
    txt(174,146+j*34,v,13.5,mx=680)
starts=[('minimal','Minimal'),('simple','Simple'),('A-strict','Detailed A')]
table(245,['同一条初始 skill','不训练','Skill-S','SkillOpt','Skill-S 相对起点','SkillOpt 相对起点'],
      [[label,fmt(m(k+'-unchanged'),3),*[fmt(m(k+'-36-3-'+b),3)for b in arms[:2]],*[delta(m(k+'-36-3-'+b)-m(k+'-unchanged'),3)for b in arms[:2]]]for k,label in starts],
      [168,98,103,103,170,170],(1,),34)
para(L,415,A,'不训练也给三个位置，重复使用同一条 skill。Detailed A 训练前就有 8.780 分，Skill-S 只增加 0.023 分。Minimal 下，Skill-S 三个 seed 都低于起点，其中 bin packing 平均 −9.196 分。',13.5,20)
callout(477,84,'一个实际错误   /   Minimal，Skill-S，seed 91502','一条 skill 要求选分数最小的路线。Agent 把公式移到 bin packing，却给剩余空间越大的 bin 越高分。这里取最高分，结果程序偏爱开新 bin。这份代码能跑，40 道题均分却只有 −54.12。')
# training trajectory
head('DETAIL    /    EXPERIMENT 3','第 5 代之后，Skill-S 还有进步吗？','这里画的是训练时用来选 skills 的 36 道 selection 题。第 6 页另外用新题检验，这两种分数要分开看。')
ys=[[t['all_three']['selection'] for t in train['runs']['simple'][s]['rounds']]for s in seeds]
mu=list(map(avg,zip(*ys)))
assert len(mu)==12 and all(len(v)==12 for v in ys)
for j,(s,color) in enumerate(zip(seeds,[blue,red,teal])):legend(L+139*j,148,'Seed '+s,color)
legend(L+418,148,'三次平均',ink)
txt(R,148,'Selection set score，越高越好',12,False,muted,'r')
plot(L,173,A,173,[(blue,ys[0]),(red,ys[1]),(teal,ys[2]),(ink,mu)],0,6,[0,2,4,6],range(12),lambda i:'G'+str(i))
para(L,398,A,'G0 从同一条 skill 出发，用 LS 和 CS 各生成一条候选。后续按固定顺序用 LS、CS、LR、SYN，每代新增三条，六选三。筛选还会看 design 题和重写是否稳定，所以图中分数偶尔会下降。',13.5,20)
txt(L,452,f'G5 用满 36 次机会，平均 {fmt(mu[5],3)} 分。到 G11 用满 72 次，平均 {fmt(mu[11],3)} 分。',14,True)
callout(477,84,'继续训练的收益主要来自一次 run',f'Seed 91501 从 {fmt(ys[0][5])} 升到 {fmt(ys[0][11])}，另外两次只提高了 {fmt(ys[1][11]-ys[1][5])} 和 {fmt(ys[2][11]-ys[2][5])}。看见几代不变，还不能断定训练已经收敛。')
# 10
head('DETAIL    /    EXPERIMENT 1','上一稿改坏后，怎样让下一稿恢复？','从原来的 90 条搜索中，找出 60 条出现明显下降的搜索。每条取第一次比历史最佳低至少 1 分、但代码仍然能跑的时刻。')
para(L,146,A,'固定那一稿和 skill。四种 prompt 各重新问两次，共 480 次。每种写法有 120 次机会。如果下一稿在 28 道 design 题上没有失败，且平均分追平或超过历史最好分数，就算恢复。',13.5,20)
ca=context['all']['means']
table(194,['交给 agent 的内容','恢复次数','有失败的稿数','另 12 道题平均分'],
      [[label,str(round(120*ca[k]['recovered']))+' / 120',str(round(120*ca[k]['failures'])),fmt(ca[k]['fresh'])]for k,label in [('original','原 prompt，给上一稿和分数'),('role','再讲清问题名称、职责和打分方式'),('history','再附上历史最好代码和两稿平均分'),('both','两种额外信息都给')]],
      [350,131,142,189],(0,),31)
para(L,379,A,'四种写法都很少恢复。给 agent 看更好的版本，并没有稳定地让它改回来。这个实验只看下一稿，而且专门选了曾经下降的情况。',13.5,20)
topic(446,'直接把历史最好版本拿来改，结果会怎样？')
bp=read('best-parent/result.json')['rows']
hp=avg(bp[s+'-set']['10']['set']for s in seeds)
para(L,474,A,f'另一次实验用 Skill-S 训练后留下的 skills。两组都保存最好版本，区别在于每次交给 agent 的母稿。写到 H10，接着最新稿改的 set score 是 {fmt(par("set",10),3)}，每次拿最好稿改是 {fmt(hp,3)}。这里只比较了三个训练 seed。',13.5,21)
txt(L,550,'两项实验都保留原结果。增加上下文也会增加输入 tokens，不能据此单独判定 agent 是否理解任务。',12.3,False,muted)
# 11
head('DETAIL    /    EXPERIMENTS 2–3','同样的调用次数，怎样分配更有用？','这页区分两件事。重新开始一次 inner search 会重新写第一稿。继续改则沿用上一稿和它的成绩。')
topic(143,'固定 skill，重用 Experiment 1 的五次搜索记录')
r=p['replay']
table(160,['每个问题的总稿数','一条 search','两条 search','更多次重启'],
      [[str(n),*[k.replace('x',' × ')+'     '+fmt(r[k]['overall'],3)for k in vals]]for n,vals in [(10,('1x10','2x5','5x2')),(20,('1x20','2x10','4x5'))]],
      [185,209,209,209],(),30)
para(L,280,A,'例如 5 × 2 表示从头写五次，每次两稿，再用 design 题选一份程序。各组合都在 12 道 selection 题上验证。多次重启值得继续试，但这里用了相互重叠的记录，还不能确定最优次数。',13,19)
topic(351,'72 次时 Skill-S 平均分更高，但只在 seed 91501 赢过 SkillOpt')
table(368,['训练预算','方法','Seed 91501','Seed 91502','Seed 91503','均值','SD'],
      [[str(n),names[b],*[fmt(ll(s,k),3)for s in seeds],fmt(m(k),3),fmt(m(k,'set','sd'),3)] for n in (36,72)for b in arms[:2] for k in ['simple-'+str(n)+'-3-'+b]],
      [116,127,121,121,121,111,95],(0,2),27,12.5)
para(L,530,A,'额外把同一批程序跑遍三套新题。72 次的 Skill-S 按训练 seed 分组，均分的 SD 为 2.50。按题目分组，SD 为 0.30。这批结果里，训练和写代码一起带来的波动更大。仍然只有三个训练 seed。',12.5,18,muted)
# 12
head('DETAIL    /    EXPERIMENT 3','为什么换一种失败处理，排名就变了？','训练好的 skills 和它们写出的程序全部保持原样。只把程序做失败的那道题交给参考算法，分数就从 −100 变为 0。')
topic(146,'同样是 72 次机会，分开看三个问题')
frows=read('failure_sensitivity.json')['rows']
def frow(b):
    key=f'simple-72-3-{b}'
    v=frows[key]['mean'];pro=agg[key]['by_problem']
    assert abs(m(key)-v['raw']['set'])<1e-8
    return [names[b],*[fmt(pro[f]['mean']['set'],3)for f,_ in probs],str(round(3*v['raw']['failed_programs']))+' / 81',fmt(m(key),3),fmt(v['case']['set'],3)]
table(165,['方法','TSP','CVRP','Bin packing','出错程序','原 set score','改用参考后'],
      [frow(b)for b in arms],[150,95,106,123,112,113,113],(0,1),30,13)
txt(L,338,'每种方法有 3 个 seed × 3 条 skills × 3 次独立搜索 × 3 个问题，共 81 份程序。任一题出错或没生成可用代码就计一次。',12.2,False,muted,mx=A)
topic(381,'拆开看一组   /   SkillOpt，seed 91501，bin packing')
para(L,408,A,'每条 skill 各写三份程序。一共九份，有三份在 40 道题上全部失败。另外一条 skill 的三份程序虽然都能跑，平均分却只有 0、−54.74 和 −5.12。逐题选最高的三次均分后，这组仍只有 −19.96 分。',13.5,20)
callout(468,93,'主结果保留原先的失败扣分','按原规则，Skill-S 比 SkillOpt 高 1.65 分。失败时由参考算法接手，SkillOpt 反过来高 2.53 分。这个额外检查说明，比较时需要同时看算法的质量和程序能否正常运行。')
# 13
head('AUDIT    /    COST AND FAILURES','评估上限相同，实际用量有多大差别？','下表统计 simple 起点下，每种方法三个 seed 的合计。训练包括生成 skill 和写 heuristic。新题只统计重新写程序的模型用量。')
costs=u['outer']['by_condition_and_arm']
def costsrow(n,b):
    o=costs['simple-'+str(n)+'-3'][b]
    group=[q for q in u['rows']if q['experiment']==f'simple-{n}-3'and q['arm']==b]
    if any(q['train_status']!='complete'or q['readout_status']!='complete'for q in group):
        return [str(n),names[b]]+['…']*4
    return [str(n),names[b],str(sum(z['train_draws']for z in group))+' / '+str(n*3),*[f"{o[k]['tokens']:,}"for k in ['train','readout','total']]]
table(132,['预算','方法','实际评估 / 上限','训练 tokens','新题 tokens','合计 tokens'],
      [costsrow(n,b)for n in (36,72)for b in arms],[90,154,137,144,143,144],(0,4),25,12.2)
g=u['physical']['grand']
txt(L,380,'各方法都计入共享调用。四项实验按实际回复去重后，合计 '+f"{g['calls']:,} 次调用，{g['tokens']:,} tokens。",12.5,False,muted,mx=A)
ex=read('format-result.json')
count=len(list((D/'outer'/'runs').glob('*/simple/trace/b72-k3/*/intermediate-failure.json')))
sv=avg(q['format-36-3']['set']for q in ex.values())
txt(L,402,'另外两个起点的训练与新题 tokens 合计（Skill-S / SkillOpt）    Minimal   613,012 / 8,018,282      Detailed A   931,144 / 4,037,449',12.4,False,muted,mx=A)
para(L,433,A,f'EvoSkill 有些回复不符合文件格式。36 次预算的主结果保留了失败。单独加强格式提醒后，实际评估从 57 / 108 次增加到 100 / 108 次，set score 从 {fmt(m("simple-36-3-evo"),3)} 变为 {fmt(sv,3)}。',12.8,19)
para(L,480,A,f'Trace2Skill 在 72 次预算下有 {count} 条搜索的中间合并失败。这是运行中补充的处理规则。保留初始 skill，余下 6 次用原文评估，结果不参加选拔。该搜索仍计入对比。不能把格式问题全部归因于算法。',12.8,19)
txt(L,528,'实验 4 修正了不同 seed 共用单次 token 上限的问题。按 seed 重算，旧调用全部计入。评估次数和评分规则保持不变。',12,False,muted,mx=A)
txt(L,554,'模型为 DeepSeek V4 Flash FP8。分数 = 100 × (参考成本 / 当前成本 − 1)。每道运行失败的题记 −100。',12.5,False,muted,mx=A)
assert page==13
if not dry:
    assert not any('…' in str(k)for k in [m('minimal-36-3-set'),m('A-strict-36-3-opt')])
    assert all(a['n']==3 for a in agg.values())
    assert len(u['rows'])==57 and g['calls']==25911 and g['tokens']==73517947 and count==3
    assert [costs[label][b]['total']['tokens'] for label in ('minimal-36-3','A-strict-36-3')for b in ('set','opt')]==[613012,8018282,931144,4037449]
    assert sum(ll(s,ss(72))>ll(s,'simple-72-3-opt') for s in seeds)==1
    assert all(ll(s,ss(72))>ll(s,ss(36)) for s in seeds)
    assert all(ll(s,'minimal-36-3-set')<ll(s,'minimal-unchanged')for s in seeds)
pdf.showPage();pdf.save();doc=PdfReader(io.BytesIO(buf.getvalue()));assert len(doc.pages)==page
assert all(len(z.extract_text())>160 for z in doc.pages)
if not dry:assert all('…' not in z.extract_text() for z in doc.pages)
out.parent.mkdir(exist_ok=True,parents=True);tmp=out.with_suffix('.part');tmp.write_bytes(buf.getvalue());tmp.replace(out)
print(out,page,len(buf.getvalue()))
