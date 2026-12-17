"""Supplement to A/B/C. Report all development variants and the locked comparison."""
import sys,os,math,json,csv
from pathlib import Path
from collections import defaultdict
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'abc-dec15'))
from report_tools import *
DEST=OUT/'pdf'/'Skill-S-follow-up.pdf'
MAIN_ONLY=(__name__=='__main__' and '--main' in sys.argv)
N={'set':'Skill-S 原版','informed':'SkillOpt + 信息','opt':'SkillOpt','start':'S0 x 3',
   'transfer':'Transfer','prior':'Prior','rewrite':'Rewrite','postopt':'SkillOpt + 重选',
   'same':'同一条 x 3','top':'单条选前三','match':'一起选三条'}
class Report(Doc):
    def __init__(self):
        super().__init__()
        self.c.setTitle('Skill-S   /   Testing three changes to skill generation')
        self.c.setSubject('Development, paired confirmation, deployment and benchmark sensitivity')
    def start(self,name,title,sub):
        if self.n:self.c.showPage()
        self.n+=1
        self.rect(0,0,W,4,teal)
        self.tx(L,32,'SKILL-S    /    '+name.upper(),10.9,True,teal)
        edition='Main comparison' if MAIN_ONLY else 'Main comparison and supplementary checks'
        self.tx(R,32,edition+'    /    '+time.strftime('%d %B %Y'),10.7,True,muted,'right')
        self.tx(L,71,title,24,True,w=span)
        self.tx(L,99,sub,13.3,False,muted,w=span)
        self.rule(589)
        nav=[(1,'Result'),(2,'Change'),(3,'Method'),(4,'Seeds'),(5,'Use'),(6,'Curves'),(7,'Tokens'),(8,'Example'),(9,'Checks'),(18,'Inner search')]
        if MAIN_ONLY:nav=nav[:8]
        elif self.n>=9:
            nav=[(1,'Result'),(9,'Tasks'),(10,'Prompt'),(11,'Budget'),(12,'Use'),(13,'Flow'),
                 (14,'Cost'),(15,'Labels'),(16,'BP'),(17,'Feedback'),(18,'H4'),(19,'H2')]
        else:
            nav.insert(-1,(17,'Feedback'))
        x=L
        labels=[str(i)+'   '+label for i,label in nav]
        required=sum(width(cap,10.1,i==self.n) for cap,(i,_)in zip(labels,nav))
        gap=min(18.,(R-L-110.-required)/(len(nav)-1))
        assert gap>=8.
        for target,text in nav:
            caption=str(target)+'   '+text
            length=self.tx(x,607,caption,10.1,self.n==target,teal if self.n==target else muted)
            self.c.linkRect(caption,'sec'+str(target),(x-2,H-611,x+length+2,H-597),relative=0,thickness=0)
            x+=length+gap
        assert x-gap<R-109
        self.tx(R,607,f'Follow-up     /     {self.n:02d}',10.3,True,teal,'right')
        self.c.bookmarkPage('sec'+str(self.n));self.c.addOutlineEntry(name,'sec'+str(self.n))
def get(n,**match):
    with (ROOT/'tables'/(n+'.csv')).open()as z:
        return [r for r in csv.DictReader(z)if all(r[k]==str(v)for k,v in match.items())]
def at(n,**match):
    g=get(n,**match);assert len(g)==1,(n,match,len(g))
    return g[0]
def S(m,stage='confirm'):
    return at(stage+'_summary',method=m)
def pair(k,other='informed',m=None):
    return at('confirm_pairs',metric=k,first=m or chosen,second=other)
def row(m,keys,ps='confirm'):
    v=S(m,ps)
    return [N[m]]+[d(v[k],3)for k in keys]
def interval(u):
    return '['+d(u['lo'],2)+', '+d(u['hi'],2)+']'
def title(q):
    a=pair('set');b=pair('gain');h=pair('held_gain')
    q.start('01    /    Confirmation',f"Skill-S {N[chosen]}    /    写新 skill 时，给 agent 看难题上的代码示例",
            '这是 A/B/C 之后的新实验。3 个旧 seeds 用来选改法。下面的成绩只用 6 个新 seeds 和一批共同的 120 道新题。')
    comp=['start','set','informed',chosen]
    q.tbl(121,['每次交 3 条 skill','Set','Fixed','Gain','换代码 Set','换代码 Fixed','换代码 Gain'],
        [row(m,['set','fixed','gain','held_set','held_fixed','held_gain'])for m in comp],
        [1.42,.78,.8,.75,1.08,1.17,1.14],highlight={3},rh=26.8,sz=12.7,hs=11.75)
    q.lines(270,['Set     每条 skill 指导 agent 独立写 3 次程序。每道题先把每条 skill 的 3 次成绩平均，再挑最高分。最后平均 120 题。',
                'Fixed   同一个问题的 40 道题只能用同一条 skill。各问题选测试平均分最高的一条。互补收益 Gain = Set − Fixed。',
                '换代码   用其中两次在同一批题上的成绩选赢家，第三次计分。三种轮换取平均。第 5 页再看事先选的效果。',
                '读分数   Set 和 Fixed 越高越好，0 分表示和参考算法一样。换代码后如果 Fixed 很低，Gain 也可能显得很高。'],12.25,18.4)
    q.text(357,f"{N[chosen]} 减 SkillOpt + 信息    /    正数表示 {N[chosen]} 得分更高",14,True,teal)
    parts=[('Set',a),('Gain',b),('换代码后的 Set',pair('held_set')),('换代码后的 Gain',h)]
    q.tbl(368,['比较指标','平均差','配对差的 95% 区间','胜 / 平 / 负'],
          [[name,d(v['mean'],3),interval(v),' / '.join(v[k]for k in ('wins','ties','losses'))]for name,v in parts],
          [1.4,.95,1.45,1.0],rh=22,sz=12.5,hs=11.6)
    q.note(488,[verdict1,verdict2],57,12.4)
    q.text(564,'4 个配对差的 95% 区间都跨过 0，尚不能判断哪一方稳定领先。区间用 t 分布估算，仅考虑换 seed 的波动。',11.75,col=muted)
    if not MAIN_ONLY:
        control=at('independent_summary',method='independent')
        q.text(581,f"第 17 页有一个重要对照。保留相同的组合筛选，让 agent 独立提案，Set 达到 {f(control['set'],2)}，Gain 为 {f(control['gain'],2)}。",11.8,True,teal)
def development(q):
    q.start('02    /    Development','修改的是写 skill 的方法，全程没有手改生成的 skill',
            '旧版按行编辑。A/B/C 的主预算下，102 次提案中有 31 次保留了原文。我们想先搞清楚，放宽编辑形式是否足够。')
    q.text(134,'从同一条简短的 S0 开始，每次多加一个条件',14.1,True,teal)
    q.lines(159,[
        'Rewrite     每次直接写出一条完整的 skill。要求写清取舍、具体步骤和例外。单次输出上限从 950 提到 1,680 tokens。',
        'Prior          在 Rewrite 上给一条可选建议。看得到后续任务时，可以先模拟把剩下的工作做完，再决定第一步。',
       'Transfer    在 Prior 上再给实例反馈。找出当前 set 覆盖较弱的 8 道 design 题，展示旧候选在这批题上的两次分数，',
        '                  以及其中较弱的那份代码片段。候选可以来自以前被淘汰的 skill。新 skill 要由 agent 自己写出。'],12.6,20.7)
    q.text(256,'先做小实验    /    91501 至 91503，训练记录可复用，测试时统一重新写程序',14,True,teal)
    order=['start','set','opt','rewrite','prior','transfer']
    q.tbl(271,['3 个开发 seeds','Set','Fixed','Gain','换代码后的 Set','换代码后的 Gain'],
        [row(m,['set','fixed','gain','held_set','held_gain'],'dev') for m in order],
        [1.5,.88,.88,.88,1.35,1.4],highlight={order.index(chosen)},rh=24.8,sz=12,hs=11.65)
    q.lines(468,[
       '挑选规则    先要求平均 Set 同时超过 S0 和原版，且换代码后的 Gain 为正。符合条件的改法中，比较两种 Set 的较低值。',
       '例如 Transfer 的 Set 为 3.91，换代码复核是 2.65，所以按较低的 2.65 排名。开发成绩不计入 6 个新 seeds 的结论。'],12.3,19)
    passed='、'.join(N[x]for x in decision['screen']) or '没有一个改法'
    q.note(507,[f"本轮筛选中，{passed}通过条件。按锁定规则选择 {N[chosen]}。",devcomment],61,12.65)
def methods(q):
    prior=chosen in ('prior','transfer')
    assert prior
    q.start('03    /    Protocol','每个 seed 怎样从一条 S0 训练出三条 skill',
            '模型为 DeepSeek V4 Flash FP8。每个方法完整训练 6 次，seeds 为 91701 到 91706。每次有 36 次训练评估机会。')
    q.text(130,'1     一次 evaluation 评一条 skill，由 agent 写出 3 × 2 版代码',14.1,True,teal)
    q.lines(152,[
       'S0 建议先选眼前成本低的合法动作。若成本相近，尽量给以后多留选择。每条 skill 都用于下表的三个问题。',
       '每个问题先写 H1，在 28 道 design 题上看反馈，再改成 H2。失败较少的版本留下，失败数相同时比 design 平均分。',
       '保留的程序再做 12 道 selection 题。这 12 题帮助挑 skill。H1 和 H2 比较时看不到它们的分数。'],12.45,19.8)
    q.text(223,'2     Outer loop    /    两边都看到任务接口、输入限制和 Prior 建议',14.1,True,teal)
    q.lines(246,[
       'Skill-S Transfer    从 S0 再写两条，凑成初始 3 条。之后 5 代，每代写 3 条。每条独立评两次，(3 + 5 × 3) × 2 = 36。',
       '每代从 3 条旧的和 3 条新的中选 3 条。先减少在 design 题上出错的成员数，再看每种组合的两项成绩，各占一半。',
       '第一项用 75% 的两次平均分，加上 25% 的较低分，逐题挑最高分。第二项用一次的成绩挑赢家，用另一次计分。',
       '算这两项时，design 和 selection 各占一半。这样能检查某条 skill 是否只靠一次写得特别好的程序入选。',
       'SkillOpt + 信息    3 条独立 chains 都从 S0 开始。每条训练 4 epochs，输出 1 条 skill。每条 12 次机会，共 36 次。',
       '沿用原有反思、编辑和接受规则。写 skill 的 agent 也看到上述补充信息。复用缓存同样占机会。'],12.45,19.8)
    q.text(379,'3     Test    /    固定三条 skill，重新写程序',14.1,True,teal)
    q.lines(402,[
       '每个问题由每条 skill 各指导 3 次独立搜索，每次仍用 28 道 design 题在两稿中选一份，共保留 3 × 3 × 3 = 27 份。',
       '每个问题有 2 种规模和 2 种设置，每种组合各 10 道新题，一共 120 道。测试调用另计。'],12.45,19.8)
    q.tbl(447,['问题','规模','两种设置','参考算法'],[
       ['TSP','20 或 36 个点','均匀或聚团','最近邻'],
       ['CVRP','16 或 28 位客户','一般或紧容量','最近的可行客户'],
       ['Online bin packing','40 或 64 件','小件或较大件','Best Fit']],[1.37,1.41,1.3,1.25],rh=23.5,sz=12.1,hs=11.65,left=4)
    q.text(563,'分数 = 100 × (参考成本 / 实际成本 - 1)，越高越好。运行失败记 -100。评估机会相同，tokens 分开核算。',11.9,col=muted)
def differences(q):
    q.start('04    /    Paired seeds','平均分背后，哪些训练真的提高了',
         '下面每行是一对训练。选中改法和 SkillOpt 用同一个 seed，先各自算分再相减。右侧三列为每个问题各自的 Set 差。')
    rows=[]
    for seed in range(91701,91707):
        a,b=[at('confirm_seeds',seed=seed,method=k)for k in (chosen,'informed')]
        rows.append([str(seed)]+[d(float(a[f])-float(b[f]),3)for f in ('set','fixed','gain','held_gain','tsp_set','cvrp_set','bp_set')])
    rows.append(['平均']+[d(pair(f)['mean'],3)for f in ('set','fixed','gain','held_gain','tsp_set','cvrp_set','bp_set')])
    q.tbl(123,['Seed','Set','Fixed','Gain','换代码 Gain','TSP','CVRP','Bin packing'],rows,
         [1,.88,.91,.9,1.24,.85,.92,1.17],rh=25.3,sz=12.4,hs=11.4,highlight={6})
    q.text(353,'分开看三个问题    /    下面是各方法的 Set 分数，不再相减',14.1,True,teal)
    ms=['start','set','informed',chosen]
    q.tbl(369,['方法','TSP','CVRP','Bin packing','测试程序出错数'],
          [row(m,['tsp_set','cvrp_set','bp_set'])+[str(sum(int(z['failed_programs'])for z in get('confirm_seeds',method=m)))+' / 162']for m in ms],
          [1.5,.95,.95,1.1,1.45],rh=24.8,sz=12.4,hs=11.6,highlight={3})
    if MAIN_ONLY:
        q.note(506,[familycomment,'一份程序只要有一道题失败就计入出错数。评分仍然逐题计算，出错的题记 −100，成功的题保留实际成绩。'],52,12.4)
    else:
        case=get('packing_example',case=1)
        assert len(case)==9 and sum(r['bins']=='40' for r in case)==7
        assert all(r['reference']=='12'and r['bins']in ('12','40')for r in case)
        assert all(r['actions'].startswith('0 1 ')for r in case if r['training_id'] in ('s02','s15'))
        q.note(503,['91706 的第一道 bin packing。容量 100，先放 30，再放 16 能剩 54。s02 和 s15 给旧 bin 打 −54，新 bin 打 −1。',
                '分数高的被选中，第二件就开了新 bin。9 份程序都运行成功，7 份最终用了 40 个 bin，Best Fit 只用 12 个。'],54,12.15)
    gain=at('sensitivity_confirm_pairs',budget=36,penalty=-100,metric='gain')
    q.text(578,f"测试程序有一题出错就计数，只有该题记 −100。把 seeds 和各类题目同时重抽 10,000 次，Gain 差的中间 95% 为 [{d(gain['boot_low'])}, {d(gain['boot_high'])}]。",11.7,col=muted)
def controls(q):
    q.start('05    /    Controls','逐题挑最好的 skill，实际能用上多少',
         '前几列在解题后看赢家。最后两列在写程序前选好 skill。数值越高越好。每行都在相同的新题上评分。')
    show=[chosen,'same','match','top','informed','postopt']
    q.tbl(128,['交出的 3 条 skill','Set','Gain','换代码 Gain','按问题预选','按相似题预选'],
          [row(m,['set','gain','held_gain','one_family','one_near'])for m in show],
          [1.52,.83,.8,1.16,1.14,1.3],rh=25.1,sz=12.1,hs=11.5,highlight={0})
    q.lines(327,[
          '同一条 x 3    训练选出单条表现最好的保留成员，复制 3 份，独立写代码。这个对照也能因写法不同产生 Gain。',
          '一起选三条    看完整候选池，找组合后覆盖好的三条。单条选前三用同一批候选，按单条表现排名。',
          'SkillOpt + 重选    额外从 SkillOpt 的全部提案中按互补性选 3 条，含被拒提案。它与标准输出分开计分。'],12.3,19.7)
    q.text(403,'在写新程序之前就选定一条 skill    /    Blind selection',14.4,True,teal)
    q.lines(427,[
          '按问题预选    每条只用训练时的第一次实现，在每个问题的 12 道 selection 题上选平均最好的 skill。',
          '按相似题预选    上述平均分占一半，与当前地图最像的 3 道 selection 题的分数占另一半。平分时取等概率的期望。',
          '相似性只看地图大小、聚集程度和容量压力。bin packing 看不到未来物品，沿用按问题预选。'],12.45,20.2)
    q.note(496,[blindcomment,'我们把所有 skill 都跑了一遍来核对选择效果。预选没有看到这些分数，表里也没有把节省的调用算成实际收益。'],62,12.45)
    dupe=at('format_control',seed=91705,method=chosen)
    assert int(dupe['unique_format'])==2 and int(dupe['n_options'])==2
    q.text(578,f"Seed 91705 有两条 skill 只差标题符号和句号。分别去掉其中一条再平均，这个 seed 的 Set 从 {d(dupe['set'])} 变成 {d(dupe['reduced_set'])}。",11.6,col=muted)
def budget(q):
    q.start('07    /    Cost','训练预算和真实调用', '每行合计该阶段所有 seeds。一个 M 是一百万 tokens。相同请求在不同方法里各计一次，单独比较方法时用这张表。')
    rows=[]
    for stage,items in [('dev',['set','opt','rewrite','prior','transfer']),('confirm',['set','informed',chosen])]:
        for method in items:
            s=get(stage+'_seeds',method=method)
            def total(k):return sum(int(r[k])for r in s)
            rows.append([('开发   'if stage=='dev'else'确认   ')+N[method],
                      f"{total('train_draws')} / {total('opportunities')}",f"{total('train_calls'):,}",
                      M(total('train_tokens')),M(total('test_tokens')),f"{total('tokens'):,}"])
    if not MAIN_ONLY:
        for m,n in [('independent','独立提案'),('direct','只给提示')]:
            s=get('independent_seeds',method=m)
            assert len(s)==6
            a,b=total('train_tokens'),total('test_tokens')
            rows.append(['对照   '+n,'216 / 216' if m=='independent'else '0 / 0',f"{total('train_calls'):,}",M(a),M(b),f"{a+b:,}"])
    q.tbl(124,['阶段与方法','实际 / 机会','训练 calls','训练 tokens','测试 tokens','合计 tokens'],rows,
          [1.68,1.06,.99,1.05,1,1.14],rh=25.1 if MAIN_ONLY else 21.65,sz=12.0,hs=11.2,highlight={7})
    q.text(383,'去掉共享和历史复用之后，实际新增多少',14.4,True,teal)
    phys=[r for phase in ('dev','confirm') for r in get(phase+'_physical')]
    actual=sum(int(r['tokens'])for r in phys)
    calls=sum(int(r['calls'])for r in phys)
    if not MAIN_ONLY:
        extra=get('independent_physical')
        actual+=sum(int(r['total_tokens'])for r in extra)
        calls+=sum(int(r['calls'])for r in extra)
    caps=at('confirm_proposal_summary',method=chosen,operator='all')
    q.lines(408,[
          f"这几组实验共新增 {calls:,} 次有计量的调用，合计 {actual:,} tokens。包含选择方式的对照和重复 S0。",
          f"确认时 {N[chosen]} 的 102 次提案有 {caps['limit']} 次用完输出额度，最终 18 个位置里有 {caps['retained_limit']} 条可能被截断。保留原结果。",
          'SkillOpt 沿用公开 trainer 的四个 epochs 和 batch size 40。每次从 84 道 design 题轮流取 80 道，按两批反思。',
          '36 次是这项研究给每个 seed 的训练预算。相同的提案允许缓存。开发阶段用历史版本，确认阶段加上完整的任务说明。'],12.3,19.6)
    coverage=('第 8 页用同类地图解释互补。其他检查完成后，会附在同一份报告中，单独计算用量。' if MAIN_ONLY else
              '训练成本含写 skill 和写程序。第 14 页另列补充实验的总用量，并比较原始 A/B/C 在相同 token 范围内的表现。')
    q.note(494,[costcomment,coverage],55,12.35)
    q.link(L,572,'SkillOpt, p. 8','https://arxiv.org/pdf/2605.23904#page=8')
    q.link(L+123,572,'Pinned trainer','https://github.com/microsoft/SkillOpt/tree/1729976294d07511131d391063da5fce22353d60')
    q.link(L+252,572,'MTHS, ICML 2026','https://proceedings.mlr.press/v306/liu26ge.html')


def seed_chart(q):
    q.start('06    /    Validation','多给几次机会，保留的 set 如何变化',
            '训练中每隔 6 次机会记录当时的 Set 分数。各方法用训练时保留的代码，做同样的 36 道 selection 题。')
    seeds=list(range(91701,91707))
    budgets=[6,12,18,24,30,36]
    arms=['set','informed',chosen]
    series={}
    for m in arms:
        series[m]=np.array([[float(at('confirm_trajectory',seed=s,method=m,budget=b)['set']) for b in budgets] for s in seeds])
        assert series[m].shape==(6,6)
    v=np.array(list(series.values()))
    low=float(v.min());high=float(v.max());a=high-low
    low-=.08*a;high+=.08*a
    c=q.c
    for i,(m,color,origin)in enumerate(zip(arms,[steel,rust,teal],[L+37,L+307,L+577])):
        right=origin+210
        q.tx((origin+right)/2,140,N[m],13.1,True,color,'center')
        def x(u):return origin+(right-origin)*u/5
        def y(t):return H-155-155*(high-t)/(high-low)
        def path(seq,w,cb):
            c.setLineWidth(w);c.setStrokeColor(HexColor(cb))
            for u in range(5):
                c.line(x(u),y(seq[u]),x(u+1),y(seq[u+1]))
        for k in np.linspace(low,high,5):
            q.tx(origin-6,H-y(k)+3,f(k,1),9.4,False,muted,'right')
            q.rule(H-y(k),origin,right,line,.55)
        c.saveState()
        c.setLineCap(1)
        for obs in series[m]:path(obs,.9,('#A5B6C0','#E3B28F','#A0D3C8')[i])
        avg=series[m].mean(0)
        path(avg,2.25,color)
        for u,k in enumerate(budgets):
            c.setFillColor(HexColor(color));c.circle(x(u),y(avg[u]),2.35,fill=1,stroke=0)
            q.tx(x(u),325,str(k),9.6,False,muted,'center')
        c.restoreState()
    q.text(350,'细线是一次训练，粗线是 6 个 seeds 的平均。表中前 6 列分数对应粗线。最后一列只换代码，题目和 skill 文字不变。',12.35,False,muted)
    checks=[at('confirm_rewrite_summary',method=m) for m in arms]
    assert all(abs(float(a['saved_set'])-series[m].mean(0)[-1])<1e-7 for m,a in zip(arms,checks))
    rows=[[N[m]]+[f(v)for v in series[m].mean(0)]+[f(float(a['fresh_set']))]for m,a in zip(arms,checks)]
    q.tbl(365,['评估机会']+[str(n)for n in budgets]+['36 后重写'],rows,
          [1.58,.85,.85,.85,.85,.85,.85,1.15],rh=24.5,sz=12.15,hs=11.25,highlight={2})
    q.lines(483,['看最后两列。到第 36 次时保留三条 skill。把文字交给 agent，从头写 Python，再做原来那 36 道题。',
       '每条 skill、每个问题，Skill-S 前后都用两份程序的平均分，SkillOpt 都用一份。新代码从三份里取，所有取法等权平均。'],12.05,19.25)
    q.note(514,[curvecomment,'训练时这些题帮助选过旧代码，所以重写后的分数可能下降。换新代码、换新题的结果见第 1 页。'],60,12.35)

def example(q):
    q.start('08    /    Example','同样是 16 个客户的 CVRP，为什么还要保留三条 skill',
        'Seed 91701 的 Transfer。三张地图的车容量都是 40。每条 skill 分别指导 agent 独立写三份程序，下面列出每份的实际分数。')
    samples=get('switch_examples',method=chosen)
    start=samples[0]
    use=[r for r in samples if all(r[k]==start[k] for k in ('seed','problem','size','setting'))]
    assert (start['seed'],start['problem'],start['size'],start['setting'])==('91701','cvrp','0','normal-capacity')
    assert [(int(r['case']),int(r['slot']))for r in use]==[(1,3),(13,2),(29,1)]
    routes=get('switch_routes',instance=use[1]['instance'])
    assert len(routes)==9 and all(
       ((int(z['trips'])==3 and z['tour'].startswith('0 16 0 ') and f(z['distance'],3)=='5.576')if z['slot']=='2'
        else (int(z['trips'])==2 and 5.716<float(z['distance'])))for z in routes)
    show=lambda r,j:'  /  '.join(d(r[f's{j}_r{h}']) for h in range(1,4))
    q.tbl(120,['地图','Skill 1','Skill 2','Skill 3','赢家'],
        [['#'+r['case'].zfill(2)]+[show(r,j)for j in (1,2,3)]+['Skill '+r['slot']]for r in use],
        [.68,2,2,2,.72],rh=27,sz=12.05,hs=11.9,
        marks={(i,int(r['slot'])):teal for i,r in enumerate(use)})
    q.lines(249,[
        '地图 13 上，Skill 2 的三份程序都先单独送客户 16。虽然要跑三趟，总距离只有 5.576，比另外两条跑两趟都短。',
        '我们要求九份程序全部成功，且赢家最差的一次也要高于另外六次。表里列出了这组中每条 skill 第一次这样胜出的地图。',
        '地图 29 上，Skill 1 也达到了这个要求，但只领先 0.24 分。换过赢家和分数提高很多是两件事。'],12.15,17.9)
    q.text(311,'同类题目中换过赢家的组数',14.1,True,teal)
    q.text(330,'每个 seed 共 12 组。每组固定问题、规模和分布。下表按 TSP、CVRP 和 bin packing 分开数，再合计。',12.35,col=muted)
    table=[]
    for m in ('same','top','informed',chosen):
        vals=[at('switch_summary',method=m,part=k) for k in ('tsp','cvrp','bp','all','early','later')]
        table.append([N[m]]+[r['changed']+' / '+r['groups'] for r in vals])
    q.tbl(346,['方法','TSP','CVRP','Bin packing','全部','前 3 个 seeds','后 3 个 seeds'],
        table,[1.53,.73,.73,1.1,.82,1.21,1.21],rh=23.6,sz=12.15,hs=11.55,highlight={3})
    a,b=[at('switch_summary',method=m,part='all')for m in (chosen,'informed')]
    assert a['shared_eligible']==b['shared_eligible']
    late,late_b=[at('switch_summary',method=m,part='later') for m in (chosen,'informed')]
    assert late['shared_enough']==late_b['shared_enough']
    def total(m,j):
        results=get('switch_margins',method=m,margin=j)
        assert len(results)==6
        return sum(int(z['groups'])for z in results)
    labels=[int(at('switch_seeds',method=chosen,part=s)['shared_changed'])for s in range(91701,91707)]
    assert labels==[3,5,6,6,0,0]and a['format_changed']==a['shared_changed']
    q.note(476,[f"只看双方 18 份程序都成功的题。至少有两道这种题的 {a['shared_enough']} 组里，Transfer 有 {a['shared_changed']} 组换过赢家，SkillOpt 有 {b['shared_changed']} 组。",
            f"看过前 3 个 seeds 后才加这项检查。后 3 个 seeds 的 {late['shared_enough']} 组中，Transfer 的 {late['shared_changed']} 组都来自 91704，SkillOpt 的 {late_b['shared_changed']} 组来自 91706。"],56,12.35)
    q.text(553,'按 91701 到 91706 排列，Transfer 各有 '+ '、'.join(map(str,labels))+' 组。合并第 5 页的近似重复指令后，总数不变。',11.75,col=muted)
    q.text(574,f"事后再把门槛提高。每次都要领先超过 1 分，两边剩下 {total(chosen,1)} 和 {total('informed',1)} 组。超过 5 分后，剩下 {total(chosen,5)} 和 {total('informed',5)} 组。",11.75,col=muted)
def supplement(q):
    q.start('09    /    Benchmarks','bin packing 的三种规则，换个输入方式会怎样',
        '取 EoH-S 公开的三个 runs，每个只取排在文件首位的规则。没有用这些题挑规则，也没有训练 Skill-S。')
    q.lines(136,[
      '同一件物品到达时，现有的 bin 中有两个能放下，另有 20 个空 bin。我们的接口给出 3 个选择，原代码给出 22 个。',
      '20 个空 bin 的容量相同，选哪个都一样。但它们会改变中位数，进而影响使用中位数的规则如何评估前两个 bin。'],12.65,20)
    keys=['ABC','grid-64','grid-200','grid-1000']
    def getval(group,mode):return at('published_packing_summary',group=group,interface=mode)
    def cells(k):
        one,all_=[getval(k,v)for v in ('one','all')]
        assert one['run3_count_change']=='0' and one['best_fit_count_change']=='0'
        return [dict(zip(keys,['A/B/C 原题','64 件','200 件','1,000 件']))[k],one['n'],
            one['fewer']+' / '+all_['fewer'],one['more']+' / '+all_['more'],
            d(one['public_only'])+' / '+d(all_['public_only']),one['run1_count_change']+' / '+one['run2_count_change']]
    q.text(187,'前 3 组斜线都按“一个空 bin / 全部空 bin”排列。最后一列列出两个规则各有多少题改了箱数。',12.7,True,teal)
    q.tbl(201,['题目','题数','少于 Best Fit','多于 Best Fit','三条逐题取最高分','改箱数  R1 / R2'],[cells(k)for k in keys],
        [1.18,.6,1.25,1.25,1.66,1.4],rh=25.8,sz=12.2,hs=11.2)
    q.lines(356,[
       '每道题从三条规则里挑箱数最少的。前两列计数统计它比 Best Fit 少用或多用箱子的次数。剩下的题持平。',
       '新题用 15 种 Weibull 参数，每种 4 条物品流。三个长度共享前缀。R3 和 Best Fit 的箱数都不随空 bin 个数变化。'],12.5,20)
    q.text(426,'另一个单目标任务    /    Permutation flow shop',14.3,True,teal)
    a=at('pfsp_reference_summary',group='all')
    q.lines(450,[
       '20 个作业都按同样的机器顺序加工。要找一个所有机器共用的作业顺序，让最后一个作业尽早完成。',
       f"在 30 道 Taillard 题中，NEH 之外的两个手写变体至少有一个在 {a['beats_reference']} 题胜出。允许逐题挑规则的 Gain 是 {f(a['gain'],3)}。"],12.55,19.4)
    q.note(492,[packingcomment,'这些检查衡量题目是否能区分算法。它们并不能代表训练出来的 skill 的成绩。'],58,12.6)
    q.link(L,570,'EoH-S, Appendix','https://arxiv.org/pdf/2508.03082v2#page=11')
    q.link(L+125,570,'EoH-S evaluator','https://github.com/FeiLiu36/EoH-S/blob/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/code/llm4ad/task/optimization/online_bin_packing_set/evaluation.py#L171-L211')
    q.link(L+245,570,'Three priority rules','https://github.com/FeiLiu36/EoH-S/tree/7d4b1f77d1b101125cd713b1d247e3a2e46cf407/heuristics/obp_heuristics')
    q.link(L+382,570,'Taillard instances','https://people.brunel.ac.uk/~mastjjb/jeb/orlib/files/flowshop2.txt')
    q.link(L+515,570,'NEH','https://doi.org/10.1016/0305-0483(83)90088-9')

def pack(fragments,dest):
    q=Report()
    for frag in fragments:frag(q)
    assert len(fragments)==q.n==(8 if MAIN_ONLY else 19)
    q.finalize(dest)
def complete():
    for z,n in [('dev',3),('confirm',6)]:
        assert len(get(z+'_physical'))==n
        assert all(int(k['policy_before_readout'])==1 for k in get(z+'_physical'))
        assert all(int(u['n'])==n for u in get(z+'_summary'))
        assert all(abs(float(v['set'])-float(v['fixed'])-float(v['gain']))<1e-8 for v in get(z+'_seeds'))
        assert all(float(r['test_calls'])==54 and int(r['opportunities']) in (0,36)for r in get(z+'_seeds'))
    assert chosen==json.loads((ROOT/'choice.json').read_text())['method']
    assert len(get('confirm_cases'))==6*120*8
if __name__=='__main__':
    assert sys.argv[1:] in ([],['--main'])
    from conclusions import *
    decision=json.loads((ROOT/'choice.json').read_text())
    chosen=decision['method']
    complete()
    sections=[title,development,methods,differences,controls,seed_chart,budget,example]
    if not MAIN_ONLY:
        import appendix
        sections += [supplement]+appendix.register(globals())
    pack(sections,DEST)
