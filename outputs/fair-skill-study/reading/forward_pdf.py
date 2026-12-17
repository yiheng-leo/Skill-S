"""Chinese plain-language report for the registered fresh comparison."""
from guide_pdf import Sheet,FONT,pdfmetrics,canvas,A4,H,W,X,R,B,INK,SOFT,ACCENT,MUTED,RULE,PdfReader
from training_paths import ROOT,HERE,read
from statistics import fmean
from pathlib import Path
import tempfile,subprocess
OUT=ROOT/'forward-study'
def n(v):return f'{v:.3f}'
def sgn(v):return f'{v:+.3f}'
def w(*q):return [*q,B-sum(q)]
def make():
    x=read(OUT/'comparison.json');z=x['means'];d=x['paired']['native'];stats=read(OUT/'stats.json')
    cost=read(OUT/'costs.json')
    docs={'initial':'共同起点','native':'SkillOpt','set':'Skill-S','individual':'末轮改按个人选'}
    assert cost['complete'] and stats['gates']['blocks']['601']['joint_screen'] and not stats['gates']['blocks']['501']['joint_screen']
    assert abs(d['set']['diff']+.0066)<.0001
    dest=OUT/'report-zh.pdf'
    c=canvas.Canvas(str(dest),pagesize=A4,pageCompression=1)
    c.setTitle('Skill-S 与 SkillOpt | 六次独立训练与两批新题')
    a=Sheet(c,5)
    def p(i,title,desc):
        if i>1:c.showPage()
        assert pdfmetrics.stringWidth(desc,FONT,10.3)<B
        a.start(i,title,desc)
    def put(y,limit,t):
        end=a.para(y,t)
        assert end<=limit,(y,end,limit,t[:22])
    def tbl(y,h,rows,widths,hi=(),step=25):
        return a.table(y,h,rows,widths,highlight=hi,step=step,fs=10)
    p(1,'平均分几乎相同，互补性呢？','2026 年 12 月 13 日    /    六次新训练，两批共 240 道新题。所有 skill 都在测试前锁定。')
    a.focus(142,'Skill-S 得 9.762 分，SkillOpt 得 9.769 分。六次中赢两次、输四次。换一份程序后，Skill-S 的互补收益在两批中都更高，但只有第二批通过全部原定标准。')
    a.heading(225,'先看这四组成绩')
    tbl(240,['组合','平均分','TSP','CVRP','bin packing','无效评分'],
        [[label]+[n(z[m][k]) for k in ['set','tsp','cvrp','bp']]+[str(round(z[m]['invalid']*6))] for m,label in docs.items()],w(117,77,72,72,90),(2,))
    put(377,449,'分数越高越好。0 分代表和参考算法一样。上表每道题都让三条 skill 各自生成的程序比赛，知道成绩后挑最好的一条。每行有 6,480 个评分，同一份代码会做 40 道题。')
    a.heading(470,'为什么还不能说训练让 Skill-S 变强了？')
    put(486,568,'把双方共同拿到的三条初始 skill 原样保留，平均能得 9.905 分。Skill-S 比起点少 0.143 分。最后一行也用 Skill-S 提出的候选，只在最后一次按各自均分选前三条。一起选比这样多得 0.144 分，六次里有三次打平。')
    a.heading(589,'六次相差多少？')
    tbl(605,['训练编号','501','502','503','601','602','603'],
        [['Skill-S 减 SkillOpt']+[sgn(v) for v in d['set']['values']]],w(128,64,64,64,64,64))
    put(670,772,'前三次用第一批新题，后三次用第二批。同一批内比较，六次都在预先定的落后不超过 0.5 分范围内。平均差的配对 95% 区间为 −0.481 到 +0.468。区间跨过 0，当前数据仍允许两种方法各自领先。')
    p(2,'一个 set 到底多帮了多少？','用一张 TSP 地图举例。每条 skill 有三份新程序，每份都可以在这张图上跑一次。')
    a.heading(151,'第一步    看完分数再挑')
    put(167,253,'先把 A 的三份程序在这张图上的分数平均。B 和 C 也这样算。三条里最高的均分就是这张图的成绩。每张图都可以换赢家。再和两个做法比较，看看多得了几分。')
    put(239,304,'一个做法是在所有题上用同一条最好的 skill。另一个做法是每个问题固定一条，比如 TSP 全用 A，CVRP 全用 B。两者都允许看完测试成绩再决定。')
    tbl(312,['方法','比全程用一条多得','比每个问题一条多得','换程序后多得'],
        [[label]+[sgn(z[m][k]) for k in ['gain','within','redraw']] for m,label in docs.items()],w(128,126,149),(2,))
    a.heading(472,'第二步    把用来选人的程序换掉，看它还能不能赢')
    put(489,589,'只看前两份程序，选出这张图上最好的 skill，再选出整个 TSP 上最好的 skill。现在只让这两条的第三份程序比赛。每一份轮流当第三份。最后一列表示逐题选比按问题选多得几分。它仍然用过同一张图的成绩，不能告诉我们怎样事先挑对 skill。')
    tbl(596,['换程序后多得','第一批','第二批','两批平均'],
        [[label]+[sgn(fmean([r['redraw'] for r in list(x['by_seed'][m].values())[i:i+3]])) for i in [0,3]]+[sgn(z[m]['redraw'])] for m,label in [('native','SkillOpt'),('set','Skill-S')]],w(140,123,123),(1,))
    put(688,780,'Skill-S 这个收益比 SkillOpt 多 0.211 分，配对 95% 区间为 −0.071 到 +0.492。它在两批里都领先，仍有不确定性。第一批上面的前两种差值均低于 SkillOpt，所以原定目标没有全部达成。')
    p(3,'从一条 skill 到一个分数','两种方法都由同一个模型写程序。问题、起点和每条 skill 的测试机会相同。')
    a.heading(155,'01    每个问题都分三组题')
    tbl(172,['问题','改程序用','挑 skill 用','每批新题','参考算法'],[
      ['TSP','28','12','40','走到最近的城市'],['CVRP','28','12','40','走到最近的可服务客户'],['bin packing','28','12','40','Best Fit，放进最紧的箱子']],w(86,69,71,75))
    put(286,363,'前两组在所有轮次反复使用。每批新题每个问题有两种规模、两种条件，每种组合 10 道。计分是 100 ×（参考成本 ÷ 实际成本 − 1），成本是总路程或箱数。程序报错记 −100。')
    a.heading(382,'02    一次评估要写几份代码？')
    put(399,485,'给 agent 一条 skill 和 TSP 接口。它先写一份程序，在 28 张图上做题，再看旧代码和反馈改一次。保留报错少的一份。报错数相同就看均分。再用它跑 12 张选择用的图。CVRP 和 bin packing 各自重复这个过程。一次完整评估最多写 6 份代码。')
    a.heading(507,'03    两种方法怎样训练？')
    put(523,611,'Skill-S 从三条文字开始。每轮提出三条，共五轮。LS 改一条现有 skill，CS 看整个 set，尝试补上它们的弱点。每个候选都从头评估两次。保留三条时，先尽量避免出错的成员，再看原有表现和换程序以后的表现。')
    put(615,698,'SkillOpt 让三个起点各自训练。每条链有一次初评、八次快速修改和三次慢更新的机会。每次都由原训练器决定是否接受，最后每条链交一份文档。两边各有 36 次评估机会，实际花的 token 不一样。')
    put(703,780,'训练结束丢掉旧代码。每条 skill 重新评估三次。比如一条 skill 会得到三份 TSP 程序，分别在 40 张新图上打分。打分以后不再改 skill。')
    p(4,'训练曲线变平了吗？','两张图都看挑选 skill 用的 36 道旧题。浅线为六次独立训练，粗线为均值。')
    with tempfile.TemporaryDirectory() as t:
        prefix=Path(t)/'chart'
        subprocess.run(['pdftoppm','-scale-to','1790','-singlefile','-png',str(OUT/'training.pdf'),str(prefix)],check=True,capture_output=True)
        c.drawImage(str(prefix)+'.png',X,H-360,B,219,preserveAspectRatio=True)
    put(372,463,'横轴数已经用掉的评估机会。Skill-S 先把三条起点各评两次，从 6 开始。SkillOpt 三条链各初评一次，从 3 开始。两边纵轴都按每道旧题上最好那条打分。Skill-S 训练时每条平均两次，SkillOpt 用一次，曲线高度不能直接拿来判胜负。')
    a.heading(478,'Skill-S 最后一轮还有提高')
    put(493,572,'Skill-S 从 8.951 到 9.144，最后 12 次机会增加 0.142 分。SkillOpt 从 8.943 到 9.820，最后 12 次增加 0.157 分。SkillOpt 在旧题上提高更多，换到新题和新程序后，两边的平均成绩接近。现在还不能说已经收敛。')
    a.heading(591,'实际使用量')
    tbl(608,['方法','训练调用','训练 tokens','测试调用','测试 tokens'],
        [[label]+[f"{cost['methods'][m][phase][k]:,}" for phase in ('training','test') for k in ('calls','tokens')] for m,label in [('set','Skill-S'),('native','SkillOpt')]],w(101,84,116,85))
    put(697,780,'按每种方法单独使用计算。相同的起点和部分结果只请求了一次，不能把表格相加当作账单。SkillOpt 使用公开训练器和我们的连续分数接口，慢更新比较提示显示六位小数，程序仍用完整数值决定是否接受。')
    p(5,'下一轮应该先改哪里？','先看训练时发生的事。下面的检查都用旧题，不能拿来替代第 1 页的新题结果。')
    a.focus(141,'CS 总在找三条 skill 经常打平的地方。但反复打平的题，有时已经很难用不同办法做得更好。')
    a.heading(225,'先看 bin packing 的 30 次 CS 提案')
    put(241,334,'六次训练一共 48 次 CS。其中 30 次重点改 bin packing，18 次改 CVRP，没有一次重点改 TSP。最后留下的 18 条里，9 条来自起点、6 条来自 LS、3 条来自 CS。这 3 条 CS 都是针对 CVRP 提出的。')
    put(324,397,'我把每次改动前后的程序放在相同的 28 个物品序列上，各跑两份实现。30 次里有 18 次，所有物品进了哪个箱子都完全相同。改过文字，决策却没变。')
    tbl(416,['共 1,680 次对比','动作相同','动作不同但箱数相同','省箱','多用箱','无效'],
        [['CS 和原成员相比','1,122','173','10','347','28']],w(115,77,139,57,65))
    put(483,558,'这是 30 个提案 × 2 次实现 × 28 道题。反复使用同一批题，不能当成 1,680 次独立实验。模型有时会决定提前开箱，但往往浪费空间。')
    a.heading(586,'为什么还要看提前选择的成绩？')
    put(603,696,'如果现在必须在看到新题分数之前选好 skill，就用原来的 12 道题为每个问题挑一条。按这个规则，Skill-S 为 8.875 分，SkillOpt 为 8.854 分，共同起点为 9.385 分。逐题跑完再挑能展示 set 的潜力，真正使用时如何选择仍然有待研究。')
    put(701,778,'下一轮可以让 CS 轮流探索三个问题，也允许改完整的决策步骤。这样可以检查，扩大可修改的范围后，能不能发现更多真正有用的差异。')
    c.save()
    assert len(PdfReader(dest).pages)==5
    print(dest)
if __name__=='__main__':make()
