"""Short Chinese research note for the two pilots. Offline. Requires reportlab, pypdf, a Chinese TTF."""
from analyze import *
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
OUTFILE=OUT/'output'/'pdf'/'Skill-S-LACE.pdf'
OUTFILE.parent.mkdir(exist_ok=True,parents=True)
C=Canvas(str(OUTFILE),pagesize=A4)
C.setTitle('Skill-S | LACE operators and skill selection')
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
def bars(y,vs):
    # Paired differences with the same origin for all seeds, unsmoothed
    center=275; scale=375
    tx(center-13,y,'SkillOpt 高',9.4,rust,align='r');tx(center+13,y,'SYN 高',9.4,green)
    tx(L+5,y,'训练编号',9.4,muted);tx(R-8,y,'分差',9.4,muted,align='r')
    for j,(s,v) in enumerate(vs.items()):
        yy=y+22+j*20.5
        box(124,yy-3,346,.4,line)
        if abs(v)>.0001:box(min(center,center+scale*v),yy-7,abs(scale*v),8,green if v>0 else rust)
        tx(L+11,yy,s,10,dark,'Helvetica')
        tx(R-8,yy,sign(v),10,green if v>0 else rust,'Helvetica','r')
    box(center-.45,y+9,.9,121,muted)
def link(x,y,s,url):
    tx(x,y,s,9.4,blue,'Helvetica')
    C.linkURL(url,(x,H-y-2,x+width(s,9.4,'Helvetica'),H-y+11),relative=0)
study=load('results.json');main=study['fresh_both'];m=main['means'];co=main['contrasts']
old=load('../mini-set-v1/results.json')['both'];guard=load('guard-transfer.json')['same_slot']
slots=load('slots.json');rep=load('repair-results.json');limit=load('limit-results.json')
g=guard['means']['family_guard'];p=slots['both']['means']
desc={'native':'SkillOpt','initial':'初始 set','original':'原版 Skill-S','swap_LR':'最后一次用 LR','swap_SYN':'最后一次用 SYN','rank_original':'只改成按名次选'}
page(1,'01    /    WHAT CHANGED','换一个算子，Skill-S 能赢 SkillOpt 吗？','先看同一批 48 道新题。六次训练都沿用各自前四轮的结果，只改末轮的一个提案。下表是首次测量。')
note(142,['SYN 在六次里赢了四次，平均领先 0.066 分。去掉贡献最大的第 703 次后，平均落后 0.013 分。',
          '调整写程序用的随机参数后，LR 反超 SYN。两者都值得复查，尚无稳定胜出的证据。'])
head(230,'把三条 skill 放在一起，每道题拿最高分')
keys=['native','initial','original','swap_LR','swap_SYN']
table(246,['方法','总分','TSP','CVRP','bin packing','互补收益'],
      [[desc[k],*[fig(m[k][j]) for j in ('U','tsp','cvrp','bp','within')]] for k in keys],[133,65,64,64,94,85],26,(4,))
para(426,['总分越高越好。0 分表示与参考程序一样。每个问题各有 16 道题，三个问题权重相同。',
          '互补收益的算法是，先看每道题都能换 skill 时的总分，再减去每个问题固定用一条时的分数。',
          '例如 SYN 的总分是 11.016。每个问题只用一条会得到 10.294，所以逐题选择多得 0.722 分。'])
head(507,'把 SYN 和 SkillOpt 的分差按训练编号拆开看')
bars(533,{s:v['swap_SYN']['U']-v['native']['U'] for s,v in main['by_seed'].items()})
para(694,['第 703 次，SYN 改了第一段路程的权重。短距离多看重眼前成本，长距离用原始距离。',
          '比不给最后一次提案时，CVRP 的 16 道题中有 4 道变好、2 道变差、10 道没变化。',
          '同一个算子在第 801 次让整组少了 0.160 分。这里的例子解释了差异，不能代替六次的平均。'])
end()
page(2,'02    /    OPERATOR ABLATION','哪个算子真的帮了这组三条 skill？','起点、模型、每次改写的预算都保持一致。五个算子各提六次，共得到 30 份回复。')
head(155,'先看模型改了什么')
para(182,['LR 挑一条表现较好的 skill，局部改一个决定。RR 更倾向挑弱的，重新设计核心做法。',
          'CC 让 agent 看题目的特征，在两种做法之间切换。SYN 对比两条做法的优缺点，写一条新规则。',
          'DI 看三条 skill 都依赖什么假设，再尝试另一种思路。SYN 在 LACE 原文里简称 CS。'])
head(259,'三种对照都看最后选出的 set，表内分差越大越好')
def operator_row(op):
    v=study['proposals'][op].values()
    return [op,str(sum(t['edited'] for t in v))+'/6',str(sum(t['survived'] for t in v))+'/6',
            *[sign(co[k]['mean']['U']) for k in ('swap_'+op+'-skip','inc_'+op,'leave_'+op)]]
table(278,['算子','文字有变','入选','单独加入','三选组合','五个去一'],[operator_row(o) for o in OPS],
      [58,85,69,95,99,99],26,(3,))
para(461,['单独加入  /  末轮的前两个提案固定，再加入这个算子。与只保留前两个提案相比，多了多少分？',
          '三选组合  /  每轮都只有三个提案。五选三有十种组合，比较包含它的六种和其余四种的平均。',
          '五个去一  /  先用五个算子各提一次，再去掉其中一个。表里是五个都在时比去掉它时多的分。'])
note(531,['三种对照里，SYN 的总分变化都为正。LR 的特点是扩大互补收益，在三选组合里多了 0.068 分，',
          '但总分反而低了 0.014 分。其余三种没有挤进最后的 set，所以不能把组合差直接当成它们的损失。'])
head(625,'为什么还要和“少提一次”比？')
para(652,['原版最后一个提案只在第 803 次入选，恰好让新题分数降低了 0.369 分。这一条就让原版的',
          '六次平均值降低了 0.062 分。即使换成一条从没入选的 skill，也会显得比原版好。',
          'SYN 比原版高 0.123 分。其中约一半来自避开旧提案，另一半才是相对少提一次的净提升。',
          '同一批候选被用于多种组合，实际仍只有六次训练，不能当作几十次独立实验。'])
end()
page(3,'03    /    ROBUSTNESS','同一条 skill，换一次实现会怎样？','同一条文字可能让 agent 写出不同的 Python 程序。下面两次都用同一批 skill 和同样的 48 道题。')
head(154,'检查一    给每个成员分开设置随机参数')
para(181,['首次测量时，新成员和原有成员有时用了相同的随机参数。复查时让新成员继承被替换者的位置，',
          '每组的三个位置使用不同的参数。其余成员的程序不动。每条 skill 仍独立写三次程序。'])
keys=['native','original','skip','swap_LR','swap_SYN']
desc['skip']='少提一次'
table(221,['方法','首次总分','复查总分','复查互补收益','复查赢 SkillOpt'],
    [[desc[k],fig(m[k]['U']),fig(p[k]['U']),fig(p[k]['within']),'-' if k=='native' else str(slots['both']['contrasts'][k+'-native']['wins_ties_losses']['U'][0])+'/6'] for k in keys],
    [131,86,86,105,111],25,(3,))
para(394,['复查后，LR 比 SkillOpt 高 0.087 分，六次里三胜三负。与少提一次相比，LR 只多了 0.020 分。',
          'SYN 相对少提一次的提升从 +0.061 变成 -0.012。先把它留作候选，暂时不替换默认算子。'])
head(453,'检查二    先用两次程序选 skill，再用第三次程序计分')
para(480,['例如同一道 TSP 题，前两次都是 A 表现好。固定选 A，看第三次写出的程序还能不能赢。',
          '把三次轮流当第三次，比较逐题选和每个问题固定一条的差距。这项检查仍看过同一道题。'])
table(517,['复查方法','第三次总分','固定每个问题一条','逐题换 skill 的收益'],
      [[desc[k],*[fig(p[k][j]) for j in ('absolute','fixed3','redraw')]] for k in ['native','original','swap_LR','swap_SYN']],
      [134,105,139,135],25,(0,))
note(672,['LR 在第一种算法里，互补收益 0.768，高于 SkillOpt 的 0.587。换一次程序再看，',
          'LR 的收益降到 0.639，低于 SkillOpt 的 0.718。现有数据支持逐题切换有用，',
          '还不能说明我们找出的 set 在多次实现后仍然比 SkillOpt 更互补。'])
end()
page(4,'04    /    EXPERIMENT NOTES','哪些改动值得带进下一轮？','优先试 LR，保留 SYN 做对照。把挑选 set 的规则单独测试，避免同时改好几处后分不清原因。')
head(154,'挑选规则    保护退步的问题，还是只看名次？')
para(181,['先复用原训练记录，从 18 个候选中选出 3 条。若整组在某个问题上低于初始 set 就扣分。',
          '下表是这条规则在两批不同新题上的成绩。每批各 48 道，两批共用相同的六次训练和程序。'])
table(220,['测试题','保护规则','SkillOpt','保护规则互补收益','SkillOpt 互补收益'],
      [[k,fig(z['family_guard']['U']),fig(z['native']['U']),fig(z['family_guard']['within']),fig(z['native']['within'])] for k,z in
        [('第一批',old['means']),('第二批',guard['means'])]],[70,89,85,138,131],26)
para(323,['两批总分都略高，互补收益只在第一批更高。第二批去掉第 803 次后，领先缩小到 0.043 分。',
          '在原末轮候选上，按逐题最佳名次选得到 11.064 分。换成十种三选组合，改用名次反而平均少',
          '0.004 分。用同样的稳定性检查和题目权重重算，也少 0.003 分。现在没有必要全面换成排名。'])
head(404,'编辑与修复    生成不合格的回复同样计入预算')
para(431,['把可替换的文字上限从 270 词放宽到 400 词，直接使用原始回复，额外得到 5 条 DI 和 1 条 CC。',
          '它们都没有入选。RR 有 3 次输出格式错误，因此不能据此断定重写思路本身无效。',
          '在原训练的 648 次程序搜索中，20 份第一稿出错。保持原代码与错误信息，只改第二次请求。'])
table(492,['第一稿的问题','普通修改后通过','针对性修复后通过','净增加'],
      [['运行出错  ER','7 / 11','6 / 11','-1'],['超时  EI','4 / 9','5 / 9','+1']],[150,135,148,80],25)
head(603,'给复现实验的人')
para(629,['每条 skill 是一份通用文字。对每个问题独立搜索两次，每次写两版程序，用 28 道设计题留一版。',
          '另有每个问题 12 道选择题供外层选择。每条 skill 测试时有三份独立于训练的程序，先逐题求均值，',
          '再逐题取三条 skill 的最高分。分数为 100 × (参考成本 / 实际成本 − 1)，运行失败为 −100。',
          '两个路线问题参考最近邻，bin packing 参考 Best Fit。相同记录复用，六次历史均未重新从头训练。',
          'LACE 及补测共 698 次新请求，735,628 tokens。加上前一组共 920 次，972,262 tokens。'],10.2,18.5)
link(L,753,'Published paper','https://www.nature.com/articles/s42256-026-01307-8')
link(161,753,'Supplementary Fig. 5','https://media.springernature.com/full/springer-static/esm/art%3A10.1038%2Fs42256-026-01307-8/MediaObjects/42256_2026_1307_MOESM1_ESM.pdf#page=26')
link(314,753,'LACE operators on GitHub   /   d772b746','https://github.com/PJ-NTU/LACE/tree/d772b74690075f641be8077e69748ec482e9febf/lace/evolution/operators')
end()
C.save()
pdf=PdfReader(str(OUTFILE))
assert len(pdf.pages)==4 and all(len(p.extract_text())>200 for p in pdf.pages)
print(OUTFILE)

