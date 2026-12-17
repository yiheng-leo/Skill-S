"""Author's guide to the literature and the motivation figure. Local rendering only."""
import sys
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from brief_pdf import Sheet, FONT, FONT_PATH, pdfmetrics, TTFont, canvas, A4, H, W, LEFT as X, RIGHT as R, WIDTH as B, INK, SOFT, ACCENT, MUTED, RULE, PdfReader
import json
pdfmetrics.registerFont(TTFont(FONT,str(FONT_PATH)))
links={
'mths':'https://proceedings.mlr.press/v306/liu26ge.html',
'eohset':'https://doi.org/10.1609/aaai.v40i43.41038',
'lace':'https://www.nature.com/articles/s42256-026-01307-8',
'gepa':'https://proceedings.iclr.cc/paper_files/paper/2026/hash/0e9e708b6f48e14fd0ac29e167413f76-Abstract-Conference.html',
'pro':'https://proceedings.mlr.press/v306/mi26d.html',
'trace':'https://aclanthology.org/2026.emnlp-main.758/',
'div':'https://arxiv.org/html/2605.21792v1','sopt':'https://neurips.cc/virtual/2026/loc/sydney/events/spotlights-2026#event-151264','auto':'https://arxiv.org/html/2611.30139v1',
'algo':'https://arxiv.org/abs/2609.15820','mos':'https://2026.pricai.org/program/posters','e':'https://arxiv.org/abs/2610.17379',
'ref':'https://proceedings.mlr.press/v306/wu26ap.html',
'sap':'https://aclanthology.org/2026.findings-emnlp.889/',
'evos':'https://arxiv.org/abs/2611.22610',
'wiki':'https://arxiv.org/abs/2608.27454'}
class Guide(Sheet):
    def begin(self,n,title,kicker):
        self.label(X,40,'SKILL-S     /     Research notes                                      文献与论文定位',10,ACCENT)
        self.label(R,40,'2026.12.13',9.5,SOFT,'right');self.line(52)
        self.label(X,92,title,23)
        self.label(X,115,kicker,10.4,SOFT)
        self.line(789)
        self.label(X,810,'Yiheng Zeng    /    Skill-S     ·     绿色文献名可点击查看原文',9,SOFT)
        self.label(R,810,f'{n}   /   {self.pages}',9,SOFT,'right')
    def ref(self,y,k,txt,body):
        w=pdfmetrics.stringWidth(txt,FONT,11.6);assert w<B
        self.label(X,y,txt,11.6,ACCENT)
        self.c.linkURL(links[k],(X,H-y-3,X+w,H-y+13),relative=0,thickness=0)
        end=self.para(y+8,body,size=10.5,leading=16)
        if end>778:raise ValueError((txt,end))
        return end
    def check(self,y):
        assert y<781,y
        self.c.showPage()
def make():
    out=here/'literature-guide.pdf'
    c=canvas.Canvas(str(out),pagesize=A4,pageCompression=1)
    c.setTitle('Skill-S | 从一张雷达图到一个可以验证的研究问题')
    c.setAuthor('Yiheng Zeng')
    s=Guide(c,4)
    s.begin(1,'知道题型后，为什么还要一组 skills？','看左下方 Open CVRP 的 Uniform 区域。题目都属于同一种，外圈却有两种颜色交替出现。')
    im=here.parents[1]/'paper-routing-figures/02-shared-heavy-demand.png'
    c.drawImage(str(im),X+33,H-130-432,445,432,preserveAspectRatio=True,mask='auto')
    s.para(563,'每条射线是一道题。外圈标出图中四条规则里路线最短的那条，灰色表示并列。半径用十条备选规则中的最短距离除以当前距离，再乘 100，越大越好。432 道题中部分共用坐标。',color=SOFT,size=9.5,leading=14.4)
    ex=json.loads((here/'motivation-check.json').read_text())['Open CVRP / Uniform']
    assert round(ex['total_reduction_percent'],2)==4.11
    s.focus(607,'48 张均匀分布的 Open CVRP 地图里，蓝色赢 24 张，橙色赢 23 张，紫色赢 1 张。固定用总路程最短的蓝色是 375.88。每张图都能选对时，降到 360.45，少走 4.11%。')
    s.para(676,'再看两个 Heavy demand 区域。车辆容量为 40，每单需求在 16 到 28 之间，一辆车一趟最多送两单。蓝色会调整客户配对，在 CVRP 和 Open CVRP 的 48 道重需求题中，分别独赢 37 道和 48 道。')
    s.check(s.para(729,'这张图来自早期手工规则，特意寻找容易看出分工的例子。先在一批题上选规则，图里使用另外两批题。它说明分工值得研究。Skill-S 能否自动学出这样的分工，要另做实验。',size=10.3,leading=15.8))
    s.begin(2,'论文开头可以从三个问题讲起','先讲为什么要用 skill，再讲为什么需要一个 set，最后讲怎样分清是知识在起作用，还是运气。')
    s.focus(140,'这里的 skill 是写给 agent 的设计指导。heuristic 是 agent 读完之后写出的程序。程序在许多张地图上做选择。每张图上的访问顺序才是解。')
    s.heading(229,'01     已经有好代码，为什么还要保存 skill？')
    s.para(245,'如果工作一直一样，存代码就够了。若约束或能看到的信息变了，原来的做法可能需要改。值得保存的是判断条件。例如，先确认自己能不能看到全部待服务的客户，再决定要不要模拟后面的完整路线。')
    s.ref(328,'mths','MTHS   /   ICML 2026，图 2 和第 3.5 节','它同时找通用方法和具体程序。主表选一条平均表现最好的通用方法，还会换题，让模型根据通用模板写新程序。要证明我们也有迁移价值，需要在新接口上与允许改写的旧代码公平比较。')
    s.heading(421,'02     为什么要保留几条 skill？')
    s.para(439,'两条规则可能平均分接近，却分别擅长不同的题。第 1 页的图给了一个具体例子。即使每个问题固定用自己最好的一条，也可能错过同一个问题内部的分工。')
    s.ref(505,'eohset','EoH-S   /   AAAI 2026，附录图 4','它已经会选互补的程序，也已经使用 CS 和 LS。我们的 set 最后留下的是指导文字。测试时把训练时的代码全部拿走，重新生成程序，才能检验文字能保留多少分工。')
    s.heading(599,'03     它们真有分工，还是多写几次就会变好？')
    s.para(616,'把同一句话复制三份，agent 也可能写出三种不同的程序。逐题挑最好的结果，看上去仍像是彼此互补。这是需要排除的解释。')
    s.check(s.ref(689,'div','DivSkill-SQL   /   2026 年 5 月预印本，图 2','这篇已经用多条 skill 分别写 SQL，也与重复使用同一条做了比较。我们可以把问题再往前推一步。同一份程序要服务几十张地图，新写一批程序后，还是同一条 skill 在补上之前那批难题吗？'))
    s.begin(3,'哪些论文值得放进 Related Work？','优先看正式发表、能直接改变研究问题的工作。近期预印本如果很接近，也必须交代。')
    for y,(k,t,b) in zip([155,239,323,407,491,575,659],[
     ('lace','LACE    /    Nature Machine Intelligence 2026','系统研究互补的 heuristic 组合以及与问题接口的关系。结合 EoH-S 说明按实例选择有价值，再解释为什么还要验证文字重新生成程序后的表现。'),
     ('pro','Skill-Pro    /    ICML 2026','它写清一条 skill 什么时候启动、怎么执行、何时结束，并先验证再保留。对我们最有用的是检查 agent 写出的代码，是否真的在该触发时执行了那条规则。'),
     ('trace','Trace2Skill    /    EMNLP 2026 主会','它从多次成功和失败的过程里提炼能复用的经验。可借鉴的一点是，避免根据一次失败就把整条 skill 重写。先看其他程序有没有遇到同样的错误。'),
     ('sopt','SkillOpt    /    NeurIPS 2026 Spotlight，本研究的比较方法','它根据反馈逐步改一份 skill。我们用三条独立训练链，和 Skill-S 用相同起始文本、同一个写代码的 agent。使用官方训练器，但任务接口和部分配置做了适配。'),
     ('auto','AutoSECO    /    2026 年 11 月预印本','它已经把 skill 用在组合优化上，冻结指导后会让 agent 重新开发求解器。它问一条 skill 能迁移多远。我们问一组 skill 重新生成后能否在不同实例上分工。'),
     ('algo','AlgoEvo    /    2026 年 9 月预印本','它把算法设计的经验整理成 skill，交给 agent 使用。说明用 skill 指导算法设计已有先例。论文应直接讨论我们多保留几条的理由和代价。'),
     ('mos','MOSCOPT    /    PRICAI 2026 海报日程，编号 225','它能选择多条 skill 一起完成某个步骤。我们每次给 agent 一条 skill，各自独立写程序。当前逐题看结果再挑，能说明潜在收益。实际提前选对哪一条，是另一个实验。')]):
        s.ref(y,k,t,b)
    s.check(s.para(747,'这里只标注查到的发表记录。预印本尚未核实正式录用，不代表已被拒。完整出处和版本见配套文献表。',size=9,color=SOFT,leading=14))
    s.begin(4,'曲线变平，具体是哪一步停下来了？','三种横轴必须分开。改 skill 的次数、改一份程序的次数，以及重新从头生成的次数，回答不同问题。')
    s.ref(155,'pro','Skill-Pro 图 3    /    每轮训练的平均回报','作者对曲线做了平滑，并用阴影表示波动。只看后期曲线变平，还需要排除候选没有真正改变动作、修改一直没被接纳等原因。')
    s.ref(232,'mths','MTHS 图 2    /    每多试一些程序，目前最好的程序有多好','它比较四种表示方法。模板在作者的两项任务中更快找到好程序。这支持我们比较结构化版本和全文重写版本，但不能直接推出应该让 agent 改 4 次、10 次或 20 次。')
    s.ref(313,'trace','Trace2Skill 图 5    /    加入更多改动后的通过率','图里有些水平线表示一次性合并了所有改动的固定对照。如果看到一条横线就说训练收敛，就会读错这张图。')
    s.ref(390,'e','EPOCH 图 4    /    历史最低训练成本，2026 年 10 月预印本','假如第 8 轮找到长度为 85 的路线，之后都是 90，历史最低成本就会一直画在 85。我们还要画当时真正留下来的 set，并单独报告最后换代码重测的结果。')
    s.heading(481,'读完论文后，最值得做的三个检查')
    items=[('01','机会一样多','同样三次机会。A、B、C 各写一次，与训练时选出的强者 A 单独写三次相比。双方都逐题取最好。'),
      ('02','换掉代码','先用前两次结果记下每张地图上谁最好。到第三次，只看那条 skill 新写的程序。轮流把三次中的一次留出来。'),
      ('03','选之前看不到结果','只在 selection 题上决定每类题提前派谁上场。测试时不准看成绩再改主意，观察理想优势还剩多少。')]
    for y,(i,txt,b) in zip([500,567,634],items):
        s.rect(X,y,26,22,MUTED);s.label(X+7,y+15,i,10,ACCENT)
        s.label(X+37,y+15,txt,11,INK)
        s.para(y+23,b,left=X+37,width=B-38,leading=15.3,size=10.1)
    s.focus(716,'建议把研究问题收窄到这一句。给同样多的写代码机会，能否自动找到一组 skills，让不同成员在相同问题内部持续补上彼此做差的题，即使重新生成程序也能保留这种优势？')
    s.check(771)
    c.save()
    assert len(PdfReader(out).pages)==4
    print(out)
if __name__=='__main__':make()
