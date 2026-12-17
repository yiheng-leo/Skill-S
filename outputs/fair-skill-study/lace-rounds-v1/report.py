"""Short Chinese research note for the five-round comparison. Offline. Requires reportlab, pypdf, a Chinese TTF."""
from analyze_rounds import DIR as OUT, read as load, avg, families
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor as col
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pypdf import PdfReader
import os
Z='Cn'
pdfmetrics.registerFont(TTFont(Z,os.getenv('CHINESE_FONT','/System/Library/Fonts/Supplemental/Arial Unicode.ttf')))
W,H=A4
OUTFILE=OUT/'output'/'pdf'/'Skill-S-five-rounds.pdf'
OUTFILE.parent.mkdir(exist_ok=True,parents=True)
C=Canvas(str(OUTFILE),pagesize=A4)
C.setTitle('Skill-S | Five rounds of LR and SYN')
C.setAuthor('Skill-S research notes')
L,R=42,W-42
ink='#142D43';dark='#294256';muted='#506676';light='#EEF3F6';line='#CFDDE1';green='#076B60';mint='#E6F4F1';rust='#B54B2C';blue='#3868A1'
def width(s,sz,f):return pdfmetrics.stringWidth(s,f,sz)
def tx(x,y,s,sz=10,c=ink,font=Z,align='l',limit=None):
    s=str(s)
    if limit and width(s,sz,font)>limit:sz=sz*limit/width(s,sz,font)
    w=width(s,sz,font)
    start=x-w/2 if align=='c' else x-w if align=='r' else x
    assert start>=22 and start+w<=W-22 and y<=H-22,(s,x,y,w)
    C.setFont(font,sz);C.setFillColor(col(c));C.drawString(start,H-y,s)
def box(x,y,w,h,c):
    C.setFillColor(col(c));C.rect(x,H-y-h,w,h,stroke=0,fill=1)
def rule(y):box(L,y,R-L,.75,line)
def page(n,tag,title,sub):
    box(L,34,20,3,green)
    tx(L+29,39,'SKILL-S    /    '+tag,9,green,'Helvetica-Bold')
    tx(R,39,'RESEARCH NOTE     13 DEC 2026',8,muted,'Helvetica-Bold','r')
    tx(L,82,title,22,ink,limit=R-L)
    tx(L,107,sub,10.6,muted,limit=R-L)
    rule(122)
    rule(792)
    tx(L,810,'SKILL-S    /    TSP    +    CVRP    +    ONLINE BIN PACKING',8,muted,'Helvetica-Bold')
    tx(R,810,f'{n}    /    4',9,green,'Helvetica-Bold','r')
def head(y,s):tx(L,y,s,14.3,green,limit=R-L)
def para(y,lines,sz=10.7,step=19):
    for i,t in enumerate(lines):tx(L,y+i*step,t,sz,dark,limit=R-L)
def note(y,lines):
    box(L,y,R-L,18.5*len(lines)+19,mint)
    box(L,y,3,18.5*len(lines)+19,green)
    for i,t in enumerate(lines):tx(L+13,y+21+18.5*i,t,10.6,green,limit=R-L-25)
def table(y,headers,rows,weights,h=26,mark=(),sz=10.3):
    bounds=[L+(R-L)*sum(weights[:i])/sum(weights) for i in range(len(weights)+1)]
    for j,row in enumerate([headers]+rows):
        if not j or j-1 in mark or j%2==0:box(L,y+h*j,R-L,h,ink if j==0 else mint if j-1 in mark else light)
        for i,t in enumerate(row):
            a,b=bounds[i:i+2];num=bool(i) and all(ord(ch)<128 for ch in str(t))
            tx(a+8 if i==0 else b-8,y+h*(j+.66),t,sz,'#FFFFFF' if not j else green if j-1 in mark else ink,
               'Helvetica' if num else Z,'l' if not i else 'r',b-a-15)
    rule(y+h*(len(rows)+1))
def end():C.showPage()
def fig(x):return f'{x:.3f}'
def sign(x):return '0.000' if abs(x)<.0005 else f'{x:+.3f}'

from draw import plot
from analyze_rounds import names
import csv
d=load('results.json');m=d['means'];c=d['contrasts'];co=load('coverage.json');ti=load('failure-check.json')
fee=load('costs.json');u=fee['per_method_including_shared']
labels=['初始 set','SkillOpt','原版 Skill-S','只加 LR','只加 SYN','LR + SYN']
desc=dict(zip(names,labels))
both=c['joint-native'];seeds=list(d['by_seed'])
page(1,'01    /    RESULTS','五轮训练后，组合版在六次比较中赢了五次','Skill-S 在原来的搜索中加入 LR 和 SYN。比较对象是接入同一套做题和评分流程的 SkillOpt。')
note(139,['在同一批 120 道新题上，组合版平均 9.646 分，SkillOpt 平均 9.276 分，差 0.370 分。',
          '最一致的提升在 CVRP，六次都赢。TSP 赢四次。bin packing 六次都打平。'])
head(225,'先看三条 skill 一起能拿多少分')
table(239,['方法','总分','TSP','CVRP','bin packing','同类题互补收益'],
      [[desc[a]]+[fig(m[a][k]) for k in ['U','tsp','cvrp','bp','within']] for a in names],[105,67,62,69,86,96],25,(5,))
para(436,['每条 skill 指导 agent 写程序。对同一道题，先把这条 skill 三次写程序的分数取平均，',
          '再从三条 skill 里取最高分。120 道题等权平均，最后再对六次训练取平均。分数越高越好。',
          '最后一列衡量同一类问题里，逐题换 skill 比固定一条多得多少分。第 3 页有真实例子。'],10.4,17)
head(513,'六次分开看，领先幅度有多大')
table(526,['训练编号']+seeds,[[desc[a]]+[fig(r[a]['U']) for r in d['by_seed'].values()] for a in ['native','joint']]+
      [['组合版减 SkillOpt']+[sign(q) for q in both['U']['values']]],[115]+[65]*6,23,(2,),10)
para(642,['第 803 组贡献了总领先幅度的 58%。暂时去掉这一组，另外五组平均仍领先 0.188 分。',
          '六个配对分差的 95% 区间为 −0.124 到 +0.864，包含零。这六组沿用以前的训练编号，',
          '共用一批新测试题。结果支持继续研究组合版，还不足以断言它能稳定胜出。'],10.55,18)
rule(712)
para(733,['单题分数 = 100 ×（参考成本 ÷ 实际成本 − 1）。0 分表示与参考算法持平，程序无效记 −100 分。',
          'TSP 和 CVRP 用最近邻作参考，成本是总路长。online bin packing 用 Best Fit，成本是箱子数。'],9.65,16.5)
end()
page(2,'02    /    TRAINING','训练中，每一轮改了什么','LR 和 SYN 借鉴自 LACE。四个版本从相同的三条通用 skill 出发，全部自动改写，不用经验卡。')
head(151,'粗线是六次平均，细线是每次的真实分数')
plot(C,L,H-482,R-L,311,d['curves'])
para(503,['横轴 0 是初始 set，1 到 5 是五轮更新。纵轴只看 36 道验证题，每题取三条 skill 中的最高分。',
          '这些题用来选 skill。右下角从 9.103 升到 9.714，第五轮还在涨，五轮数据不足以判断是否收敛。',
          '灰线有重合。第 803 组从 9.480 升到 11.134，第 703 组几乎没变。'],10.45,17)
head(586,'外层改 skill，内层把 skill 写成能跑的程序')
para(612,['外层每轮提三条新 skill，和上轮留下的三条一起选出新 set。原版 LS 改进一条，CS 寻找缺口。',
          'LR 优先从排名靠前的 skill 里选一条，只改一个决策。SYN 对比两条强弱不同的 skill，',
          '找出较弱那条可能占优的条件，再写一条新规则。组合版各替换三次，剩余九次沿用原版。',
          '内层让每条 skill 分别指导 TSP、CVRP 和 bin packing 的程序设计。每个问题先写一版，',
          '看 28 道训练题的反馈再改一版。优先保留出错更少的，同样可靠时选平均分高的。',
          '这套流程独立做两遍，再用每个问题另 12 道验证题评分。最终选 set 时同时看两批题，',
          '优先排除训练中出错的组合，也看换一版程序后，原来胜出的 skill 还能不能做好。'],10.25,20)
end()
page(3,'03    /    COMPLEMENTARITY','平均分最低的 skill，为什么值得留下','第 802 组 LR + SYN 的最终 set 中有 s04、s10 和 s12。先只看它们做的 40 道 CVRP 新题。')
head(154,'如果只看平均值，最容易删掉 s04')
with (OUT/'member-wins.csv').open(encoding='utf-8-sig') as f:
    data=[r for r in csv.DictReader(f) if r['seed']=='802' and r['method']=='joint' and r['family']=='cvrp']
table(169,['skill','来源','40 题平均','独自胜出题数','删掉后 set 平均少得'],
      [[q['id'],q['origin'],fig(float(q['mean'])),q['unique_wins'],fig(float(q['loss_if_removed']))] for q in data],
      [74,70,105,116,153],26,(0,))
para(296,['s04 的平均成绩只有 2.180，但在第 7、22 和 29 题上，它都比另外两条更好。还有 7 道题',
          '由多个成员并列第一。这里把原来的程序固定住，只拿走一条 skill，观察同一批题会损失多少。'],10.45,17)
p=load('frozen.json')['teams']['802'];rows=load('scores.json')['rows']
scores=[[avg(v) for v in zip(*(rows[t]['scores'] for t in slot))] for slot in p['tags']['joint']]
assert p['ids']['joint']==['s04','s10','s12']
table(334,['新 CVRP 题号','s04','s10','s12','有 s04 多得'],
      [[str(j)]+[fig(q[j+39]) for q in scores]+[sign(scores[0][j+39]-max(q[j+39] for q in scores[1:]))] for j in [7,22,29]],
      [134,77,77,77,115],24,(1,))
note(449,['第 22 题最明显。只用 s10 和 s12，最好拿 19.216 分。加上 s04 能拿 29.235 分。',
          's04 每走一步，都先模拟走完目前能服务的客户，再选下一站。它在这三张地图上有用。'])
head(537,'把这个问题放回全部六组')
table(551,['逐题换 skill 的收益','TSP','CVRP','bin packing','三类平均'],
      [[desc[a]]+[fig(co['means'][a][f]['gain']) for f in families]+[fig(m[a]['within'])] for a in ['native','original','joint']],
      [156,74,74,102,88],24,(2,))
para(670,['先允许每个问题固定用 set 中平均最好的那条，例如所有 CVRP 题都用同一条。然后改成每道题',
          '各选最好的一条。两次总分相减就是表中的收益。CVRP 的差异最大，0.978 对 0.332。',
          '这里能先看到分数再选 skill。它说明成员能相互补足，agent 能否在看分数之前选对还需验证。',
          '在 bin packing 上，组合版和 SkillOpt 的互补收益都是 0，平均分也都与 Best Fit 持平。'],10.45,20)
end()


page(4,'04    /    CHECKS','换一版程序后，谁的得分更高','先用两次写出的程序选 skill，再用第三次的程序打分。三次轮流作最后一次，取平均。')
head(151,'组合版实际得分更高，换 skill 带来的增量更小')
table(167,['比较范围','方法','每类固定一条','逐题选择','两者相减'],
    [[label,desc[a]]+[fig(ti[key]['means'][a][k]) for k in ['fixed_3rd','absolute','redraw']] for key,label in
     [('all','全部六组'),('no_failure_either_side','双方均无失败的四组')] for a in ['native','joint']],[144,80,97,88,87],25,(1,))
para(316,['以第一行为例，SkillOpt 逐题选得到 7.447 分，固定一条只有 6.548 分，所以增加了 0.899 分。',
          '第 703 组中，SkillOpt 有一次写出的两版 CVRP 程序都报错，40 题记 −100。固定选法受影响',
          '更大，导致这一组的增量达到 4.130 分。组合版和只加 SYN 版在第 803 组共用的两版 TSP',
          '程序各有一批 8 道题超时，分别计入各方法。上表前两行保留全部失败，后两行只用来查原因。',
          '这个检查仍用了同一道题之前的得分，实际使用时能否预先选对 skill，还有待验证。'],10.25,18)
head(433,'比较条件和实际花费')
para(458,['测试题提前固定，每个问题各 40 道。TSP 有 20 或 36 个城市，均匀分布或聚成几团。',
          'CVRP 有 16 或 28 位客户，车容量是 40 或 18。bin packing 有 40 或 64 件物品，分为',
          '小件较多和大件较多。每个问题的四种组合各 10 道。测试前冻结所有 skill，再重新写程序。',
          '沿用原版和 SkillOpt 的训练结果。SkillOpt 用微软原训练器接入共同的评分流程，三条初始',
          'skill 各自优化，每条最多评估 12 次。Skill-S 的 3 条初始和 15 条候选各评两次，上限也为 36 次。'],10.25,18)
table(551,['按方法计算六组开销','训练调用','训练 tokens','测试调用','测试 tokens'],
    [[desc[a],*[f"{u[a][part][k]:,}" for part in ('train','test') for k in ('calls','tokens')]] for a in ['native','original','joint']],
      [134,80,100,80,100],22,(2,),10)
para(661,['模型为 CityU DeepSeek-V4-Flash-FP8。同一条记录可以被多种方法共用，所以上表各行不能相加。',
          '本次新增 1,640 次训练调用和 1,008 次测试调用，共 2,845,373 tokens。此前为 183,680,919 tokens。'],9.95,16)
note(698,['建议保留 LR + SYN 继续验证。只加 SYN 得到 9.553，只加 LR 得到 9.301。',
          '下一轮用全新的训练编号和测试题，同时保留只加 SYN 版，确认 LR 是否真的有额外帮助。'])
end()
C.save()
doc=PdfReader(str(OUTFILE))
assert len(doc.pages)==4
for p in doc.pages:assert len(p.extract_text())>280
print(OUTFILE)

