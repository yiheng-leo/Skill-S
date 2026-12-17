"""Generate a short Chinese guide to genuinely completed, paired comparisons."""
import json,sys,subprocess,tempfile,statistics
from pathlib import Path
from evidence import read,HERE,ROOT,compute,names,methods
from guide_pdf import Sheet,FONT,pdfmetrics,canvas,A4,H,W,X,R,B,INK,SOFT,ACCENT,MUTED,RULE,PdfReader
def show(v):return f'{v:.3f}'
def signed(v):return f'{v:+.3f}'
def ci(v):return f"[{v['lo']:+.3f}, {v['hi']:+.3f}]"
def last(*q):return [*q,B-sum(q)]
def make():
    a=compute(); rows=a['data'];avg=a['means'];diffs=a['comparisons'];seeds=a['seeds'];n=len(seeds)
    assert n in (3,6)
    done=(n==6)
    dest=HERE/'results-guide.pdf'
    c=canvas.Canvas(str(dest),pagesize=A4,pageCompression=1);s=Sheet(c,7)
    c.setTitle('Skill-S 同一起点的训练比较 | 如何读这次实验')
    def page(i,title,sub):
        if i>1:c.showPage()
        s.start(i,title,sub)
        assert pdfmetrics.stringWidth(sub,FONT,10.3)<B
    def put(y,t,limit=780,**kw):
        end=s.para(y,t,**kw)
        if end>limit:raise ValueError((t[:16],end,limit))
    def tbl(y,heads,r,w,hi=(),step=24):
        return s.table(y,heads,r,w,highlight=hi,step=step,fs=9.8)
    base=diffs['skills-native'];free=diffs['free-native'];primary=base['set']
    label='两批均完成，6 次训练，240 道不同测试题。' if done else '阶段报告。仅第一批完成比较，3 次训练，共用 120 道测试题。'
    page(1,'三个 skill 一起用，成绩提高了吗？',label+'下面只把同批、同起点的结果放在一起。')
    s.focus(140,f"主实验中，Skill-S 结构化版比 SkillOpt 平均相差 {signed(primary['diff'])} 分。第一批只在一项互补指标上领先，未通过事先要求两项都领先的标准。")
    s.heading(224,'把每条 skill 重新写成程序，再看新题上的表现')
    tbl(239,['方法','平均分','TSP','CVRP','bin packing','最差 20% 均分'],
        [[names[m]]+[show(avg[m][k]) for k in ['set','tsp','cvrp','bp','worst_fifth']] for m in methods],last(118,71,70,73,83),(2,))
    put(399,'每题都看过结果后，在三条 skill 里选得分最高的一条。再把所有题平均。高于 0 表示总体超过简单参考算法。最右列单独看每次训练分数最低的 24 道题。',450)
    s.heading(473,'差距有多确定？')
    comparisons=[('skills-native','结构化版与 SkillOpt'),('skills-initial','结构化版与共同起点'),('skills-individual','结构化版与末轮按个人选'),('free-native','全文重写与 SkillOpt')]
    tbl(488,['前者减后者','平均分差','前者胜出次数','95% 配对区间'],
        [[caption,signed(diffs[key]['set']['diff']),f"{diffs[key]['set']['wins']} / {n}",ci(diffs[key]['set'])] for key,caption in comparisons],last(176,74,103),(0,))
    put(626,'区间按每次独立训练的成对分差计算，假定测试题固定。只要区间跨过 0，就要保留两种方法都有可能领先的解释。这些区间没有为多次比较作调整。',680)
    put(687,'共同起点已经包含人为总结的好做法。只有比它更好，才能把额外收益归给训练。末轮按个人选复用了结构化版的候选，只改最后一次选择。全文重写是补充实验，存在文字截断，见第 5 页。')
    page(2,'训练和测试各在做什么？','模型是 DeepSeek V4 Flash FP8。两边从相同的三份初始文字和共享的第一批程序开始。')
    s.heading(154,'01    先固定题目，三种用途分开')
    tbl(170,['问题','改程序','选 skill','每批新测试题','参考算法'],[
     ['TSP','28','12','40','每步走到最近的城市'],['CVRP','28','12','40','选能服务的最近客户'],['bin packing','28','12','40','Best Fit，优先放得最紧']],last(88,58,65,89))
    put(283,'同一组训练题反复用。TSP 有均匀和聚集地图，CVRP 有普通和较小容量，bin packing 有小物品和大物品。每种都有两种规模。每批测试题由三个独立训练 seed 共用。',339)
    s.heading(356,'02    inner loop 把一条 skill 变成三份程序')
    put(368,'以 TSP 为例。agent 先按 skill 写第一版，在 28 张图上跑。再看同一条 skill、旧程序和分数或报错，写第二版。先挑报错少的，失败数相同就看均分。选好的版本再跑 12 张 selection 图。另两个问题也这样做，各写自己的程序。',440)
    s.heading(463,'03    outer loop 决定接下来改哪一条、留下哪三条')
    put(475,'Skill-S 从三条开始。每轮用 LS 改进一个成员，用 CS 寻找能补弱点的不同想法，两种合计每轮提出三条，共五轮。每条都独立跑两次 inner loop。三条起点加十五条提案，合计 36 次评估机会。对同一道题，按两次均分的 75% 加较差一次的 25% 计分。逐题取最好，设计题均分和 selection 均分各占一半，选出得分最高的三条组合。',568)
    put(576,'SkillOpt 用官方训练器跑三条独立链。每条初评一次、最多八次快速修改和三次慢更新，三条合计也有 36 次机会。让每条链保留自己的最佳文档。两种训练能改变的内容和实际 token 数不同。',650)
    s.heading(664,'04    冻结文字，丢掉训练代码')
    put(678,'每条 skill 在每个问题上独立从头写三次，每次仍写两版留一版。每题先平均同一条的三次成绩，再在三条均分里取最高。每题分数为 100 ×（参考成本 / 实际成本 − 1），无效为 −100。例如参考走 110，实际走 100，得 10 分。',772)
    page(3,'同一个问题里，谁补了谁？','同一题可能有多条 skill 打平。这里用节省的分数衡量多保留几条的价值。')
    s.heading(153,'先看两个不同的比较')
    tbl(168,['方法','超过全局单条','超过每问题单条','换代码后再比','提前按问题选'],
       [[names[m]]+[signed(avg[m][k]) for k in ['gain','within_family_gain','redraw']]+[show(avg[m]['early'])] for m in methods],last(112,92,110,91),(2,))
    put(328,'第一列差值看整个 set 比所有题始终用同一条多得多少分。第二列允许 TSP、CVRP、bin packing 各固定用一条，再看逐题换人能多得几分。这两个固定赢家都允许看完测试结果再选。',397)
    put(401,'第三列只看同一题前两次生成的结果选人，再用第三次的新程序比较逐题选和按问题选。轮流留一次。负数意味着逐题挑出的赢家未能保持优势。最后一列只用训练时的 selection 成绩提前指定每个问题用谁，显示的是实际得分。',478)
    s.heading(497,'只有三次机会，第三次值得给 C 吗？')
    tbl(514,['方法','AAA','ABA','ABB','ABC','两边都赢'],
      [[names[m]]+[show(avg[m][k]) for k in ('aaa','aba','abb','abc')]+[f"{round(avg[m]['abc_strict']*n)} / {n}"] for m in methods],last(114,70,70,70,72),(2,))
    put(673,'每个问题先凭 12 道旧题挑最好的 A，再挑最能补它的 B，剩下叫 C。固定前两次给 A 和 B，最后一次分别给 A、B、C。每题从三份程序里直接取最好，再轮换生成编号取平均。“两边都赢”指 ABC 同时胜过 ABA 和 ABB 的训练次数。这个补充分析与主表的计分顺序不同。',779)
    page(4,'曲线变平，能说明训练收敛吗？','上排画保留下来的 set 在 36 道 selection 题上的分数。下排画各自决定留不留的依据。')
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'traces'
        subprocess.run(['pdftoppm','-scale-to','1760','-singlefile','-png',str(HERE/'training-paths.pdf'),str(p)],check=True,capture_output=True)
        c.drawImage(str(p)+'.png',X,H-450,B,310,preserveAspectRatio=True,anchor='c')
    td=read(HERE/'training-paths.json')['arms']
    tbl(467,['上排曲线','已训练次数','起点','终点','最后 12 格增分'],[
      [names[k],str(len(td[t]['seeds']))]+[show(td[t]['selection'][q]) for q in ('start','end','last_12_change')] for k,t in [('skills','neutral-skills'),('native','neutral-native'),('free','free')]],last(130,80,78,78),(0,))
    put(588,'横轴数评估机会。Skill-S 在第 6 格评完三个起点，之后每轮增加 6 格。SkillOpt 把三条独立链的同一步对齐，所以从第 3 格开始。黑线是不同训练的平均，阴影是最低到最高。',651)
    put(659,'上排 Skill-S 每份文字平均两次，SkillOpt 每份一次，所以两条线的高低不能直接代替同预算的独立测试。下排左、右看整组的保守分，中间看三条链的平均分。',716)
    put(728,'暂时没涨，可能是新提案太相似，也可能只是改坏了被淘汰。这个预算能展示变化过程，不能确定继续训练没有收益。',779)
    page(5,'哪些现象值得下一轮优先解决？','以下是查原因的补充分析。对照实验原封不动地保留了所有失败和被截断的候选。')
    s.heading(158,'1    一条成员能补 TSP，也可能完全不会处理 CVRP')
    put(173,'结构化版的第二次训练（seed 302）中，CS 提出了 s08。它要求从剩余城市中找离候选最近的另一个城市。文字要求空时取 0，公式却没处理只剩一个城市的情况。两次 CVRP 训练实现都在 28 道题上全部失败。其他成员能替它覆盖 CVRP，它还是进了最终 set。',253)
    put(259,'换代码重测 TSP 时，后两份程序在 40 张图中有 12 张同时严格胜过另外两条，第一份却在 40 张图上全错。若事先只看后两份，就会把这些题交给一个可能写出坏程序的成员。',317)
    s.heading(343,'2    全文重写能拿到好分数，文本质量仍有问题')
    put(358,'90 次提案中有 47 次触及 1,150 个输出 token 的上限。18 个最终位置有 7 个触及上限，5 个直接照抄了当次提示开头，两个计数有重叠。一次训练的三条最终文档都触及上限。这里能评价实际拿到的文档，无法说每次都学到了三条新的独立规则。',445)
    s.heading(468,'3    bin packing 的两种可选规则经常做出同样决定')
    put(483,'我把模板的两条规则直接写成程序，另造 96 条大物品序列。两种规则只在 5 条序列上做过不同选择，最后 96 条箱数全部相同。一个允许提前开箱的手写对照能在 26 条上赢 Best Fit，但单独用的平均分更低。这里是检查题目和动作范围，没有把手写规则加到训练里。',574)
    s.heading(601,'下一轮只改一个地方，才能看出因果')
    put(618,'只读 skill 里的公式检查空列表和变量名。第二批 45 个提案中有 13 个被标出风险，其中 8 个保留的 routing 程序出过错。其余 32 个里，5 个初稿出错，最终保留的程序全部有效。建议下轮让模型用原预算自行修复，再用新题验证。',709)
    s.focus(721,'论文目前能讨论哪些互补现象会保留，哪些会随代码重写消失。逐题看过结果再选的成绩，仍然不能说明 agent 在看到新题时能自己选对 skill。')
    page(6,'预算、基线与可复查的分差','同一个 seed 使用同一批题。表内每个差值均为 Skill-S 减去 SkillOpt，正值表示 Skill-S 较高。')
    tbl(143,['seed','结构化均分差','对全局单条增益差','同问题增益差','重写版均分差'],
        [[seed]+[signed(rows['skills'][seed][k]-rows['native'][seed][k]) for k in ('set','gain','within_family_gain')]+[signed(rows['free'][seed]['set']-rows['native'][seed]['set'])] for seed in seeds],last(58,104,134,105))
    put(331,'预先规定两批都要满足均分为正、落后不超过 0.5 分，每批至少三次中有两次达到这条差距要求，而且两项互补增益都要比 SkillOpt 大。第一批结构化版相对全局单条的增益只有 0.753，SkillOpt 是 1.093。',407)
    s.heading(426,'同一上限，实际花费怎样？')
    cost=ROOT/'neutral-study/cost-audit.json'
    if cost.exists() and done:
        charges=read(cost)['methods']
        tbl(441,['训练方法','写代码调用','改文字相关调用','训练 token','测试 token'],
            [[names[m],*[f"{charges[m]['training'][k]:,}" for k in ('heuristic','operator','tokens')],f"{charges[m]['test']['tokens']:,}"] for m in ('native','skills','free')],last(116,83,107,100))
        put(557,'同一份共享结果在使用它的方法中各记一次，所以不能把各行相加当成账单。统计有成功响应记录的输入加输出。每个方法每个 seed 测试都对应 54 次写代码调用。',619)
    else:
        put(448,'先列第一批三次训练。含共享起点，不含测试。SkillOpt 实际训练用 1,316 次调用，3,977,754 个 token。结构化版用 693 次调用，773,056 个 token。剩余账本核对完成后再汇总。',560)
    s.heading(639,'还有一个影响公平性的问题')
    put(653,'SkillOpt 的官方训练器在本次任务中使用连续分，慢更新也需验证。两批 54 次跨轮更新中，模型看到的分数保留两位小数。52 对实际有变化的分数，47 对仅看这段反馈无法辨别方向。程序是否接纳修改仍使用完整分数。',728)
    put(734,'这可能影响它提出的修改。若要声称方法普遍领先，还需要提高显示精度并做一次新的配对比较。',778)
    page(7,'保留程序，还是只保留 skill？','以下两次补充检查，使用相同六次训练留下的文字和程序。没有重新训练。')
    s.heading(151,'01    先把原来的程序留着，看看重新写一次损失多少')
    keep=read(HERE/'retain-code.json')
    def kmean(m,k):
        return statistics.fmean(keep[m][seed][f][k] for seed in seeds for f in ['tsp','cvrp','bp'])
    tbl(167,['方法','保留程序','只给文字重写','重写减保留'],
        [[names[m],show(kmean(m,'cache')),show(kmean(m,'fresh')),signed(kmean(m,'fresh')-kmean(m,'cache'))] for m in methods],last(133,113,123),(2,))
    put(319,'还是原来的 240 道测试题。每条 skill 都只出一份程序，三条里逐题取最好。重写做了三轮，再平均三轮结果。结构化版有四次训练在重写后掉分，另两次持平。这里先选再平均，和第 1 页的顺序不同。',401)
    s.heading(423,'02    另外准备 96 道新题，比较三种使用方式')
    deploy=read(HERE/'deployment'/'results.json')
    tbl(439,['方法','三份取平均','每条保留一份','每个问题固定一条'],
        [[names[m]]+[show(statistics.fmean(rec['means'][k] for rec in deploy[m].values())) for k in ('average','choose','early')] for m in methods],last(130,102,124),(2,))
    put(599,'每个问题 32 道新题。第一列沿用主表。第二列先在 28 道旧题上为每条 skill 选一份代码，失败少的优先，再比均分。这两列都看完每道新题的结果再挑赢家。',661)
    put(667,'第三列更接近实际使用。用另外 12 道旧题选好一条 skill 和对应的程序，整个问题的 32 道新题都交给它。全文重写版只比 SkillOpt 多 0.011 分。',728)
    put(733,'这些是新题，程序仍然是之前那批。这里能比较怎么用它们，无法证明重新训练仍有优势。',782)
    c.save()
    assert len(PdfReader(dest).pages)==7
    print(dest)
if __name__=='__main__':make()
