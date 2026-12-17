"""Rebuild the replication report from frozen results. No model calls."""
from forward_pdf import Sheet,FONT,pdfmetrics,canvas,A4,H,W,X,R,B,INK,SOFT,ACCENT,MUTED,RULE,PdfReader,ROOT,read,n,sgn,w
from pathlib import Path
import tempfile,subprocess
OUT=ROOT/'confirm-study'
def make():
    x=read(OUT/'comparison.json');z=x['means'];d=x['paired']['native']
    cost=read(OUT/'costs.json')
    docs={'initial':'初始 set','native':'SkillOpt','set':'Skill-S'}
    assert cost['complete'] and d['set']['wins']==1 and abs(d['set']['diff']+.434)<.001
    dest=OUT/'report-zh.pdf'
    c=canvas.Canvas(str(dest),pagesize=A4,pageCompression=1)
    c.setTitle('Skill-S 与 SkillOpt | 换两批新题后，之前的领先还在吗？')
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
    p(1,'换两批新题后，之前的领先没有保住','2026 年 12 月 13 日    /    复验用了六次新训练和 240 道新题。分数越高越好。')
    a.focus(142,'Skill-S 得 10.070 分，SkillOpt 得 10.504 分。六次里 Skill-S 只赢了一次，而那一次保留了全部三条初始 skill。')
    a.heading(225,'三个版本要分开看')
    tbl(242,['实验','初始 set','Skill-S','SkillOpt','差值','赢几次'],[
        ['每次最多改三行','9.905','9.762','9.769','−0.007','2 / 6'],
        ['允许改整段，沿用上批题','9.905','9.940','9.769','+0.171','6 / 6'],
        ['改整段，换新题和训练编号','10.421','10.070','10.504','−0.434','1 / 6']],w(172,68,66,67,65),(2,))
    put(362,441,'前两行共用测试题。第二行是看过第一行的结果以后才设计的。第二行有两次训练，三条文字没变，只换了位置，成绩就变了。第三行让留下的初始 skill 待在原位，避免把换位置带来的分差算成学到的知识。')
    a.heading(464,'最后一行，六次训练各自表现如何？')
    tbl(483,['训练编号','701','702','703','801','802','803'],
        [['Skill-S 减 SkillOpt']+[sgn(v) for v in d['set']['values']],
        ['Skill-S 减初始 set']+[sgn(v) for v in x['paired']['initial']['set']['values']]],w(123,64,64,64,64,64),(0,))
    put(579,668,'前三次共用第一批 120 题，后三次共用第二批 120 题。六次平均落后 0.434 分。按六个差值估计的 95% 区间从 −0.941 到 +0.073。它包含 0，目前还不能说换一批训练就一定会输。')
    a.heading(678,'表里的分数怎样得到？')
    put(694,779,'以一张 TSP 图为例。每条 skill 让 agent 从头写三次程序，先平均这三次成绩。三条 skill 中谁的均分最高，就记谁的分。最后对所有图和物品序列取平均。这个分数允许看完结果再选，不能代表事先就能选对。')
    p(2,'掉分主要发生在 TSP','下表每行有 20 道不同的题。每道题先对同批的三次训练取平均，再比较两种方法。')
    groups=read(OUT/'groups.json')
    tbl(148,['问题','规模','条件','初始 set','Skill-S','SkillOpt','差值'],
        [[r['family'],r['size'],r['condition'],n(r['initial']),n(r['skill_s']),n(r['skillopt']),sgn(r['difference'])] for r in groups],w(86,44,70,76,75,75),(0,1,2,3),23)
    put(466,561,'规模分别指城市数、客户数、物品数。CVRP 的容量 18 比 40 更紧。bin packing 的箱子容量为 100，尺度 58 时物品通常更大。分数为 100 ×（参考成本 ÷ 实际成本 − 1）。0 分表示和参考算法相同。')
    a.heading(560,'把三类问题分开看')
    tbl(576,['方法','TSP','CVRP','bin packing','全部'],
        [[label]+[n(z[m][k]) for k in ('tsp','cvrp','bp','set')] for m,label in docs.items()],w(111,94,96,122),(2,))
    put(695,777,'四类 TSP 都落后，而且在两批里分别看，也都是这个方向。bin packing 的 80 题中，75 题双方相同。另 5 题的优势全部来自编号 803 的一次训练。这里只检验了熟悉问题里的新题。')
    p(3,'一条 skill 赢过几道题，就值得留下吗？','以第 803 次训练为例。三条起始 skill 中，最终保留 s03，并加上 CS 提出的 s14 和 s18。')
    a.heading(152,'训练时，CVRP 和 bin packing 的进步盖过了 TSP 的损失')
    tbl(170,['最后的 set 减初始 set','TSP','CVRP','bin packing'],
        [['挑 skill 用的题','−0.128','+2.437','+0.362'],['换成新题和新程序','−4.196','−0.493','+0.477']],w(176,102,101),(1,))
    put(262,348,'看 s14。它要求比较整条路线的距离，却从第一座候选城市才开始加总。假设开到它要 8 公里，之后走 12 公里，程序会用 12 公里作比较，漏掉开头的 8 公里。三次最终写出的 TSP 程序都保留了这个问题。')
    put(343,422,'看 s18。在 40 道 bin packing 题上，它比 Best Fit 好 5 道、差 27 道、相同 8 道。另外两条在这组上和 Best Fit 持平。所以逐题选最高分只留下了那 5 次进步。')
    a.heading(441,'六次合起来看，换份代码后互补还在吗？')
    put(458,542,'对每道题，先用三份程序中的两份选出表现最好的 skill。再为整个问题选出一条固定 skill。只用第三份程序给两种选法打分。每一份都轮流做第三份。这里两种选法都看过相同题目上的前两次结果。')
    z2=read(OUT/'absolute.json')['means']
    tbl(543,['方法','逐题选','每个问题固定一条','逐题选多得几分'],
        [[label]+[n(z2[m][k]) for k in ('selected_new','family_new','gain_new')] for m,label in docs.items()],w(110,95,156),(2,))
    put(666,774,'Skill-S 的差值更大，但逐题选后仍比 SkillOpt 低 0.643 分。差值变大主要因为固定一条时掉分更多。第一批和第二批分开看，只有第二批的差值领先。研究上需要同时看实得分和互补带来的额外分数。')
    p(4,'训练曲线和实际用量','细线是六次训练各自的成绩，粗线是平均。纵轴只用挑 skill 的 36 道旧题。')
    with tempfile.TemporaryDirectory() as t:
        prefix=Path(t)/'chart'
        subprocess.run(['pdftoppm','-scale-to','1790','-singlefile','-png',str(OUT/'training.pdf'),str(prefix)],check=True,capture_output=True)
        c.drawImage(str(prefix)+'.png',X,H-360,B,219,preserveAspectRatio=True)
    put(376,453,'每个问题都固定 28 道题给 agent 改程序，另有 12 道题用来挑 skill。一次评估里，agent 对三个问题分别写初稿、看反馈、改一次。两份程序先比报错次数，报错少的留下。相同就留 28 道题均分更高的。')
    put(450,536,'双方从相同的三条文字开始。Skill-S 每轮提出三条，做五轮，加上起点共 18 条，每条独立评估两次。SkillOpt 用公开训练器，各起点独立优化，每条有 12 次评估机会。两边各有 36 次，横轴就是已用的机会数。')
    put(526,594,'Skill-S 的均分从 9.103 升到 9.308，六次里三次首尾相同，一次下降不到 0.001 分。SkillOpt 从 9.216 到 9.472。两边评估次数的分配不同。曲线变平可能只是留下了原来的成员，尚无法认定收敛。')
    tbl(604,['方法','训练调用','训练 tokens','测试调用','测试 tokens'],
        [[label]+[f"{cost['methods'][m][phase][k]:,}" for phase in ('training','test') for k in ('calls','tokens')] for m,label in [('set','Skill-S'),('native','SkillOpt')]],w(101,84,116,85))
    put(695,780,'表里按各自单独运行计算，共用的请求会重复出现。双方使用同一模型和程序评估流程。SkillOpt 接入了我们的连续分数，跨轮比较的反馈显示六位小数。评估机会相同，实际 token 用量不同。')
    p(5,'如果给淘汰过的 skill 第二次机会','补充实验    /    这次重新选择成员。第 1 页的独立复验结果不变。')
    a.focus(142,'编号 701–803 的 Skill-S 从 10.070 提高到 10.298 分，和 SkillOpt 还差 0.206 分。用的是已经看过的测试题，另一次独立训练能否保住改善，仍需验证。')
    a.heading(228,'为什么重新选一次？')
    put(245,322,'原来每轮只留下三条，第二轮淘汰的成员没机会和第五轮的新成员搭配。现在把训练过的 18 份候选记录都留下，去掉重复文字，再按原来的训练题选三条。没有人手动改写中途生成的文字。')
    put(318,401,'回看版只看每题得分最高的那条。后备版轮流拿走一条，看另两条能得几分。假设 A、B、C 各得 10、7、1 分，拿掉 A 后得 7，拿掉 B 或 C 后都得 10。后备版给这组记 9 分，回看版记 10 分。')
    tbl(399,['同一行用相同测试题','原版','回看版','后备版','初始 set','SkillOpt'],
        [['逐行改，501–603','9.762','9.885','9.849','9.905','9.769'],
         ['整段改，沿用 501–603','9.940','9.991','9.944','9.905','9.769'],
         ['整段改，701–803','10.070','10.282','10.298','10.421','10.504']],w(144,68,76,75,74),(2,))
    put(522,614,'两种新选法都可以回看旧候选，也都取消了原来用一份程序选人、再换一份打分的步骤。后备版比回看版，在前两行都稍低，最后一行只多 0.016 分。现在还不能把进步归功于后备能力。')
    a.heading(625,'新成绩和初始 set 相比怎样？')
    put(643,710,'最后一行即使采用后备版，还是比原来的三条低 0.123 分。它逐题选比每个问题固定一条多得 0.535 分，SkillOpt 多得 0.450 分。这个差值有优势，但还不足以补回总分差距。')
    put(713,778,'这次复用旧训练和已有程序，新增 630 次请求，合计 631,876 tokens。接下来最值得单独检验的是，只让被淘汰的候选重新参与最后一次选拔，其他条件都不改。')
    c.save()
    assert len(PdfReader(dest).pages)==5
    print(dest)
if __name__=='__main__':make()
