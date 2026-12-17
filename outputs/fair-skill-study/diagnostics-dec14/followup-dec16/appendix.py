"""Supplementary evidence. Build only with all six paired blocks complete."""
def register(ns):
    names=('chosen','N','get','at','d','f','interval','pair','L','R','teal','muted','row','S',
           'implementationcomment','contextcomment','alloccomment','usecomment','flowcomment','tokencomment','decisioncomment','longcomment','operatorcomment','depthcomment','firstcomment','H','np','line','HexColor','rust','steel')
    for k in names:globals()[k]=ns[k]
    for phase in ('flow','rules','allocation','token','independent','depth','paired','screen'):
        assert len(get(phase+'_physical'))==6
    for phase in ('context','allocation','flow','rules','use','token','independent','depth','paired','screen'):
        assert all(int(r['n'])==6 for r in get(phase+'_summary'))
    assert len(get('context_seeds'))==6
    return [diagnosis,allocation,use,flow,window,grouping,long_packing,operators,depth,first_draft]
def paid(label):
    ctx=label=='context'
    it=get('context_seeds'if ctx else label+'_physical')
    a,b=('paid_calls','paid_tokens')if ctx else ('calls','total_tokens')
    return sum(int(v[a])for v in it),sum(int(v[b])for v in it)
def ctext(label):
    a,b=paid(label)
    return f'{a:,} calls，{b:,} tokens'
def diagnosis(q):
    q.start('10    /    Information','写代码的人和写 skill 的人，分别需要什么信息',
           '先单独改变程序员看到的规则。再单独检查 SkillOpt 写 skill 时获得的信息。两次实验的 seeds 和测试题不同。')
    q.text(134,'1    固定训练好的文字，把容易误解的三类输入输出规则讲清楚',14.2,True,teal)
    q.lines(157,[
      '拿出 A/B/C 主实验的文字重新写代码。讲清已访问的城市不在候选里、CVRP 何时可以回 depot、打分要用有限值。',
      '同样的题和请求 seed，每种方法各 162 次程序搜索。程序只要在一道测试题出错，就算一次出错。'],12.45,19.3)
    rows=[]
    for m in ('start','set','opt'):
        a,b=[at('rules_summary',method=m,condition=v)for v in ('original','clarified')]
        def errs(v):return str(round(float(v['failed_programs'])*6))
        rows.append([N[m],d(a['set']),d(b['set']),d(float(b['set'])-float(a['set'])),errs(a)+' / '+errs(b),
            d(float(b['gain'])-float(a['gain']))])
    q.tbl(194,['原 6 个 seeds','原 Set','说明后 Set','Set 差','出错数  前 / 后','Gain 差'],rows,[1.15,.94,1.01,.8,1.3,.91],
         rh=24.9,sz=12.35,hs=11.5)
    x,y=[at('paired_summary',condition=u)for u in ('original','clarified')]
    q.text(311,implementationcomment,12.2,col=muted)
    q.text(330,f"将 SkillOpt 两种提示交替再测，原提示和新提示的 Set 均值为 {d(x['set'])} 和 {d(y['set'])}，SD 为 {f(x['sd'])} 和 {f(y['sd'])}。",12.2,col=muted)
    q.text(353,'2    固定程序员收到的完整题面，只给 SkillOpt 的优化器增加信息',14.2,True,teal)
    r=at('context_summary',method='native')
    delta=at('context_pairs',first='informed',second='native',metric='set')
    items=[r,S('informed'),S(chosen)]
    rows=[[name]+[d(z[k])for k in ('set','fixed','gain','held_gain')]+[f"{round(float(z['tokens'])):,}"] for name,z in zip(
        ('SkillOpt 原提示','SkillOpt + 信息',N[chosen]),items)]
    q.tbl(368,['新 6 个 seeds','Set','Fixed','Gain','换代码 Gain','每 seed 的 tokens'],rows,
          [1.44,.8,.82,.8,1.19,1.35],rh=24.1,sz=12.1,hs=11.45,highlight={1})
    q.note(484,[f"SkillOpt 增加信息后的 Set 差为 {d(delta['mean'])}，配对 95% 区间为 {interval(delta)}。两组都用相同的上游优化逻辑。",contextcomment],60,12.35)
    q.text(569,'新增    初查 '+ctext('rules')+'。复核 '+ctext('paired')+'。优化器 '+ctext('context')+'。',11.35,col=muted)
def allocation(q):
    q.start('11    /    Allocating 36 evaluations','同样的预算，多试新 skill 还是多评一次',
        '两次实验都从 S0 开始，各用 6 个 seeds。两表的 seeds、提案和测试题不同，只在同一表内比较。最后一列是每个 seed 的均数。')
    q.text(130,'1    固定一批独立提案。生成下一条 skill 时，不看前面的分数。',13.65,True,teal)
    q.text(152,'中间三行都有 36 次机会。重复的文字也计入预算。换代码时先用两份程序选 skill，留出第三份评分。',12.15,col=muted)
    variants=[('18 条，各一次','narrow'),('36 条，各一次','breadth'),('18 条，各两次','repeat'),('30 条，复评 6 条','screen'),('36 条，各两次','full')]
    rows=[]
    for desc,m in variants:
        a=at('allocation_summary',method=m)
        rows.append([desc,str(round(float(a['draws']))),f(a['distinct'],1)]+[d(a[k])for k in ('set','gain','held_set','held_gain')]+[f"{round(float(a['train_tokens'])):,}"])
    q.tbl(164,['计划','机会','不同文本','Set','Gain','换代码 Set','换代码 Gain','训练 tokens'],rows,
         [1.51,.61,.86,.68,.69,1,1.05,1.11],rh=21.8,sz=11.85,hs=11.15,highlight={1,2,3})
    g=at('allocation_pairs',first='breadth',second='repeat',metric='set')
    q.text(315,f"36 条各一次比 18 条各两次的 Set 高 {f(g['mean'])} 分，配对 95% 区间 {interval(g)}。换代码评分，两者的高低反过来。",12.15,col=muted)
    q.text(344,'2    在带反馈的 Transfer 中，每一代都用 6 次机会。只有评过两次的候选能参加最终选择。',13.55,True,teal)
    q.text(366,'用原来的三条初始 skill。五代中，每代尝试四条，选两条各多评一次。总共写新 skill 的次数从 17 增至 22。',12.1,col=muted)
    rows=[]
    for label,a in [('每代 3 条各两次',S(chosen)),('每代 4 条，复评 2 条',at('screen_summary',method='screen'))]:
        rows.append([label]+[d(a[k])for k in ('set','gain','held_set','held_gain','one_near')]+[f"{round(float(a['train_tokens'])):,}"])
    q.tbl(378,['训练计划','Set','Gain','换代码 Set','换代码 Gain','预选 Near','训练 tokens'],rows,[1.83,.67,.68,1,1.04,.96,1.08],rh=23.8,sz=11.9,hs=11.05)
    delta=at('screen_pairs',first='screen',second=chosen,metric='set')
    q.note(463,[f"第二行减第一行，Set 相差 {d(delta['mean'])} 分，配对 95% 区间 {interval(delta)}。第二行赢了 {delta['wins']} 个 seeds。",alloccomment],62,12.35)
    q.text(546,'上表改变了评估分配。下表还改变了提案数和候选资格。两项均是补充检查，不用于替换主实验。',11.95,col=muted)
    q.text(568,'新增    独立提案 '+ctext('allocation')+'。带反馈 '+ctext('screen')+'。',11.25,col=muted)
    q.link(L+539,568,'Evaluation budget study, ICML 2026','https://proceedings.mlr.press/v306/wang26ff.html')
def use(q):
    q.start('12    /    Deployment','不知道答案时，三条 skill 还能怎么用',
       '以下是记录回放。假设为一种问题写三份代码，每条 skill 各写一份。每份程序都先在 28 道 design 题上比较两稿。')
    q.lines(135,[
       '只写一份    先按问题选 skill。加检查时，程序在 28 道 design 题中出错或均分低于 0，就改用参考算法。其余列写三份。',
       '按问题选    用三份新程序做 12 道 selection 题，保留平均最好的程序。按相似题选用第 5 页的方式给近邻加权。',
       '可执行方案    TSP 和 CVRP 把三条路线都算出来，直接用最短可行路线。在线 bin packing 必须提前用 selection 题选一份。',
       '事后挑选    连 bin packing 也允许最后才选赢家。物品已经放进去就不能反悔，这一列仅用来估算差距。'],12.5,20.1)
    rows=[]
    for m in ('start','set','same','informed',chosen):
        v=at('use_summary',method=m)
        checked=at('precheck_summary',method=m)
        assert abs(float(v['one_family'])-float(checked['family']))<1e-7
        rows.append([N[m],d(v['one_family']),d(checked['family_guard']),f(100*float(checked['family_fallback']),1)+'%']+
                    [d(v[k])for k in ('post_family','post_near','post_usable','post_oracle')])
    q.tbl(228,['确认阶段','只写一份','加检查','回退比例','按问题选','按相似题选','可执行方案','事后挑选'],rows,
         [1.44,.94,.76,.85,.92,1.08,1.06,.91],rh=25.5,sz=12.18,hs=11.52,highlight={4})
    a,b=[at('use_pairs',first=chosen,second=z,metric='post_usable')for z in ('informed','same')]
    q.lines(406,[
       f"可执行方案下，{N[chosen]} 减 SkillOpt 为 {d(a['mean'])} 分，95% 区间 {interval(a)}。减同一条重复三次为 {d(b['mean'])} 分。",
       '每条有 3 份独立实现。每个位置各取一份，共 27 种组合，先在每个 seed 内平均。每份程序在全部 40 道题上保持不变。',
       '回退比例是预选程序被换成参考算法的比例。这项补充分析仍用原始分数决定预选哪一条 skill。'],12.35,19.8)
    q.note(487,[usecomment,'多试三条路线需要更多求解时间。表中比较的是分数，未测部署时延。所有计算沿用已有输出，没有新增 API 请求。'],59,12.35)
    q.link(L,570,'Portfolio generalization, AAAI 2021','https://arxiv.org/abs/2012.13315')
    q.link(L+241,570,'SUNNY, JAIR 2021','https://arxiv.org/abs/2009.03107')
def flow(q):
    q.start('13    /    New problem','训练时没见过的排程问题，skill 还能提供帮助吗',
        '冻结原来的文字，给同一个编程 agent 一个新任务。按机器加工时间，写程序决定作业顺序。没有重新进化 skill。')
    q.lines(136,[
       'Permutation flow shop    每项作业要依次经过所有机器。把所有作业排成一个队列，目标是尽早完成最后一项作业。',
       '每次仍写两稿，先在 28 道合成题上选一稿，另有 12 道 selection 题。测试只用 Taillard 的前 30 道题，每组 10 道。',
       '这里评估的是把已有 skill 用到新的 heuristic 设计任务上。agent 可以看到新任务的题面和训练反馈。'],12.5,20.5)
    rows=[];alts=[]
    for m in ('start','set','informed',chosen):
        z=at('flow_summary',method=m)
        rows.append([N[m]]+[d(z[k])for k in ('set','fixed','gain','held_set','held_gain')]+[str(round(6*float(z['failed_programs'])))+' / 54'])
        alts.append([N[m]]+[d(at('flow_family_summary',method=m,group=u)['set'])for u in ('20x5','20x10','20x20')])
    q.tbl(211,['新任务','Set','Fixed','Gain','换代码 Set','换代码 Gain','出错程序'],rows,
          [1.44,.81,.81,.8,1.06,1.09,1.02],rh=24.7,sz=12.25,hs=11.5,highlight={3})
    q.tbl(351,['Set    /    20 个作业','5 台机器','10 台机器','20 台机器'],alts,
          [1.6,1,1,1],rh=23.7,sz=12.25,hs=11.5,highlight={3})
    q.note(482,[flowcomment,'0 分代表与 NEH 持平。题目和参考算法都变了，这一页单独报告，不并入前面的三问题均分。'],58,12.35)
    q.text(567,'新增排程测试    '+ctext('flow')+'。',11.55,col=muted)
    q.link(L+330,567,'Taillard generator and cases','https://people.brunel.ac.uk/~mastjjb/jeb/orlib/files/flowshop2.txt')

def window(q):
    q.start('14    /    Training tokens','如果约束训练 tokens，结论还一样吗',
         '以 A/B/C 的长程训练为主，在 184,235 到 797,757 tokens 的共同范围内比较。沿用训练好的文字，重新写代码做 120 道新题。')
    q.lines(135,[
       '每个上限都取预算内最后一次保存的 set。Skill-S 每完成一代记一次。SkillOpt 三条链各走一步就可以停。',
       '按比例给预算范围加权。例如 20 万到 40 万，和 30 万到 60 万，都是翻倍，占相同权重。使用每次记录的实际 token 数。'],12.45,19.9)
    menu=[('Skill-S','set'),('SkillOpt，16 epochs','opt'),('SkillOpt，较疏记录','coarse'),('SkillOpt，4 epochs','short'),('SkillOpt，允许超额','ceiling')]
    data=[]
    for desc,k in menu:
        r=at('token_summary',axis='log',method=k)
        data.append([desc,f(r['budget'],1),f"{round(float(r['train_tokens'])):,}"]+[d(r[n]) for n in ('set','fixed','gain','held_gain')])
    q.tbl(193,['训练路径','平均机会','平均 tokens','Set','Fixed','Gain','换代码 Gain'],data,
        [1.83,.82,1,.73,.76,.75,1.03],rh=25.2,sz=12.0,hs=11.3,highlight={0,1})
    z=at('token_pairs',axis='log',first='set',second='opt',metric='set')
    a,b,h=[at('token_pairs',axis=w,first='set',second='opt',metric='set')for w in ('low','high','linear')]
    q.lines(369,[
        f"前两行 Set 差为 {d(z['mean'])} 分，配对 95% 区间是 {interval(z)}。逐个 token 等权得到 {d(h['mean'])} 分。",
        f"只看区间下限，差为 {d(a['mean'])} 分。只看上限，差为 {d(b['mean'])} 分。为了避免只挑有利的上限，主比较覆盖整个范围。",
        '较疏记录    每 6 次机会才允许停。允许超额    额外给 SkillOpt 用刚好达到或超过上限的下一次结果。'],12.25,20)
    q.note(445,[tokencomment,'这是一项补充分析。用旧训练记录截取不同阶段，不能代表两边都预先知道 token 上限时会怎么安排训练。'],56,12.3)
    cols=['dev','confirm']
    a,b=[sum(int(r[k])for v in cols for r in get(v+'_physical')) for k in ('calls','tokens')]
    for phase in ['rules','context','allocation','flow','token','independent','depth','paired','screen']:
        x,y=paid(phase)
        a+=x;b+=y
    import meter
    audit=meter.audit(True)
    assert a==sum(u['calls'] for u in audit) and b==sum(u['metered_tokens'] for u in audit)
    retried=sum(u['requests_retried'] for u in audit)
    q.lines(519,['这张表只限制训练 tokens，不含测试。重新写程序共新增 '+ctext('token')+'。',
        f"整份后续实验共新增 {a:,} 次有用量回执的调用，{b:,} tokens。每份回执只计一次。",
        f"其中 {retried:,} 个请求经过重试才完成。断线时缺少用量回执，无法核对服务商对这些尝试是否另行计费。"],11.8,18.5,muted)
    q.link(L,573,'GraphSkillEvo, Fig. 3','https://arxiv.org/pdf/2609.21749#page=7')

def grouping(q):
    q.start('15    /    Skill identity','保留完全相同的程序，打乱 skill 标签会怎样',
            '对每个问题，三条 skill 各写三次程序。现在把这 9 份程序重新分成三组，看看原来的分组是否更有用。')
    q.lines(132,[
        '第一轮的 A、B、C 留在原位，第二轮和第三轮各有 6 种排法。36 种组合都算一次 Gain，取平均作为对照。',
        '原分组的 Gain 减去这个平均值，才是按真实 skill 分组多出的部分。每个 seed 只贡献一个差值。'],12.65,20)
    doc=('start','same','set','informed',chosen)
    values=[];decisions=[]
    for m in doc:
        v=at('regroup_confirm_summary',method=m,problem='all',metric='gain',penalty=-100)
        assert int(v['n'])==6 and abs(float(v['actual'])-float(S(m)['gain']))<1e-7
        values.append([N[m],f(v['actual'],3),f(v['arbitrary'],3),d(v['mean'],3),interval(v)])
        rows=[at('behavior_confirm_summary',method=m,problem=k)for k in ('tsp','cvrp','bp')]
        def action(r):
            if not r['excess']:return '—'
            return d(100*float(r['excess']),1)+' ('+r['usable_seeds']+')'
        rate=min(float(j['complete_rate']) for j in rows)
        decisions.append([N[m]]+[action(r)for r in rows]+[f(100*rate,1)+'%'])
    control=get('independent_robustness',method='independent',penalty=-100)
    g=np.asarray([[float(r[k]) for k in ('gain','arbitrary_gain','excess_gain')] for r in control])
    assert g.shape==(6,3) and np.allclose(g[:,0]-g[:,1],g[:,2])
    delta=g[:,2].mean()
    radius=2.570581835636305*g[:,2].std(ddof=1)/np.sqrt(6)
    values.append(['独立提案（第 17 页）',f(g[:,0].mean(),3),f(g[:,1].mean(),3),d(delta,3),
                  interval({'lo':delta-radius,'hi':delta+radius})])
    q.tbl(168,['6 个新 seeds','实际 Gain','重组平均','多出的分数','差值 95% 区间'],values,
        [1.48,1,1,1,1.32],rh=20.0,sz=11.9,hs=11.55,highlight={4})
    q.text(330,'换 skill 后，做出的决定也会变吗',14.5,True,teal)
    q.lines(354,[
        '让 9 份程序在参考算法走到的同一位置选下一站，或面对同样的 bins。只看至少有两个选择的步骤。',
        '表中为换一条 skill 后的分歧率，减去同一条重写时的分歧率，单位为百分点。括号内是可比较的 seed 数。'],12.25,19.5)
    q.tbl(388,['9 份都能回答的步骤','TSP','CVRP','Bin packing','最低覆盖率'],decisions,
        [1.49,1,1,1.12,1.08],rh=21.45,sz=11.85,hs=11.4,highlight={4})
    q.text(538,'最低覆盖率取三类问题中可比较步骤占比的最低值。分歧说明选择发生变化，单凭分歧无法判断哪个决定更好。',11.6,col=muted)
    q.text(562,decisioncomment,12.2,True,teal)
    q.link(L+565,562,'Portfolio bias study','https://www.cs.ubc.ca/~cchris13/docs/ijcai16_bias.pdf')

def long_packing(q):
    q.start('16    /    Longer streams','把同一份 bin packing 程序用得更久',
            '从 60 条各含 1,000 件物品的序列中，分别取前 64 件、前 200 件和全部物品。三段共用起点。')
    q.lines(134,['3 种形状和 5 种大小参数组合出 15 类分布，每类 4 条独立序列。容量为 100。每次只看当前物品和能用的 bin。',
        '保留四组方法的原程序。每行合计 6 个 seeds × 9 份程序 × 60 条序列 = 3,240 个结果。相同的程序共用运行记录。'],12.2,20.5)
    rows=[];score=[]
    for m in ['start','set','informed',chosen]:
        lengths=[at('packing_transfer_summary',n=n,method=m)for n in (64,200,1000)]
        assert all(int(z['seeds'])==6 for z in lengths)
        def rate(k):return f(100*float(lengths[-1][k]),1)+'%'
        rows.append([N[m]]+[rate(k)for k in ('fewer','equal','more','failure','changed_but_tied')])
        score.append([N[m]]+[d(z['set'],3)for z in lengths]+[d(lengths[-1][k],3)for k in ('gain','pre')])
    q.tbl(177,['1,000 件    /    对比 Best Fit','更少 bin','一样多','更多 bin','程序失败','选法变但总数相同'],rows,
        [1.97,.86,.92,.89,.87,1.45],rh=24.35,sz=12.,hs=11.15,highlight={3})
    q.text(319,'最后一列属于“一样多”的情况。程序至少一次没有选能放下且剩余空间最少的 bin，最后用的 bin 数仍与 Best Fit 一样。',11.85,col=muted)
    q.text(352,'每种长度重新计算 Set，实际在线选择要提前做',14.3,True,teal)
    q.tbl(365,['长度    /    物品数','64  Set','200  Set','1,000  Set','1,000  Gain','1,000  预选'],score,
        [1.43,.97,.98,1.02,1.12,1.1],rh=23.6,sz=12.,hs=11.15,highlight={3})
    q.note(496,[longcomment,'预选只用训练时的 selection 分数决定用哪条 skill。Set 看完整条序列后才知道哪条表现最好。'],57,12.35)
    alt=[]
    for name in (chosen,'informed'):
        items=get('packing_sensitivity',method=name,n=1000)
        assert len(items)==6
        alt.append(d(sum(float(r['set_25'])for r in items)/6,3))
    q.text(575,f'失败含程序错误或超时，记 −100。事后改记 −25 复核，1,000 件时 Transfer 的 Set 为 {alt[0]}，SkillOpt 为 {alt[1]}。',11.55,col=muted)

def operators(q):
    q.start('17    /    Proposal controls','保留组合筛选，每次独立写一条 skill',
            '这是补充对照。看过部分开发分数后，确认训练开始前就定好了做法。没有用这 6 次的结果重新挑主方法。')
    hint=chosen in ('prior','transfer')
    q.lines(134,[
        '独立提案    从 S0 出发再写 17 条。每次只看同一个起点、题目和写作要求。agent 看不到其他候选和成绩。',
        '保留不变    与改进版相同的文字格式、提示信息、提案次数和 36 次评估机会。每轮仍然选 3 条一起用。',
        ('只给提示    直接把那段建议接在 S0 后面，完全不训练。三个位置各自从同一段话生成代码。' if hint else
         '只给 S0    这一版没有额外的设计建议，所以固定文字组和起点 S0 是同一条记录。')],12.4,21)
    static='只给提示' if hint else '只给 S0'
    rows=[]
    for m,label in [('direct',static),(chosen,N[chosen]),('informed',N['informed']),('independent','独立提案')]:
        extra=m in ('direct','independent')
        v=at('independent_summary',method=m) if extra else S(m)
        rows.append([label,'0'if m=='direct'else'36']+[d(v[k],3)for k in ('set','fixed','gain','held_set','held_gain')])
    q.tbl(198,['提案方式','评估机会','Set','Fixed','Gain','换代码 Set','换代码 Gain'],rows,
        [1.39,.83,.91,.9,.85,1.07,1.09],rh=24.9,sz=12.35,hs=11.55,highlight={3})
    q.text(348,'独立提案减下列方法    /    每组都在相同的 6 个 seeds 上比较',14.1,True,teal)
    compare=[]
    for k,label in [('direct',static),(chosen,N[chosen]),('informed',N['informed'])]:
        a,b=[at('independent_contrasts',first='independent',second=k,metric=j,penalty=-100)for j in ('set','gain')]
        compare.append([label,d(a['mean'],3),interval(a),a['wins']+' / 6',d(b['mean'],3),interval(b),b['wins']+' / 6'])
    q.tbl(360,['对照组','Set 差','95% 区间','Set 胜','Gain 差','95% 区间','Gain 胜'],compare,
        [1.36,.84,1.28,.69,.86,1.28,.72],rh=23.7,sz=11.85,hs=11.1)
    extra=get('independent_robustness',method='independent',penalty=-100)
    assert len(extra)==6
    within=sum(float(a['within'])for a in extra)/6
    q.note(464,[operatorcomment,f"再细分，独立提案有 {within:.2f} 分 Gain 来自同一问题、规模和分布下，不同实例由不同 skill 取胜。"],55,12.25)
    policy=get('independent_retrieval')
    assert len(policy)==6 and {int(a['seed'])for a in policy}==set(range(91701,91707))
    family,near=[d(sum(float(a[k])for a in policy)/6,2)for k in ('family','near')]
    q.text(537,'独立提案也去掉了历史代码示例。这次只能判断整套提案流程，无法单独归因于某个 operator。上表区间没有校正多重比较。',11.5,col=muted)
    q.text(556,f"看过前三个 seeds 后，又按第 5 页规则复算独立提案。按问题预选得 {family}，按相似题预选得 {near}。这两项只作参考。",11.5,col=muted)
    q.text(575,'独立提案和只给提示共新增    '+ctext('independent')+'。已计入第 14 页的汇总。',11.5,col=muted)

def depth(q):
    q.start('18    /    Inner search','每次多写两稿，能让 skill 学得更好吗',
            '只看 Skill-S Transfer。H2 是先写一稿再改一次，H4 再多改两次。每一稿都改上一稿，最后按 28 道 design 题选。')
    q.lines(132,[
        '沿用主实验的 6 次 H2 训练。用同样的 6 个 seeds 再各训练一次 H4。测试都用主实验的 120 道新题。',
        '第 1、2 行都训练 5 代，测试写两稿。第 2 行的训练稿数翻倍。第 3 行取 H4 的第 2 代，与第 1 行的稿数相同。'],12.45,20)
    rows=[]
    for key in ('2-36-2','4-36-2','4-18-2','2-36-4','4-36-4'):
        m=at('depth_summary',method=key)
        h,b,k=map(int,key.split('-'))
        rows.append(['H'+str(h),str(b//6-1),str(int(float(m['drafts']))),'H'+str(k)]+[d(m[x],3)for x in ('set','gain','held_gain')])
    q.tbl(172,['训练','更新代数','训练代码稿数','测试','Set','Gain','换代码 Gain'],rows,
        [.77,1,1.27,.75,.92,1,1.3],rh=23,sz=12.3,hs=11.65,highlight={1})
    q.text(329,'Set 相差多少    /    训练或测试从 H2 改为 H4，正值表示分数提高',13.2,True,teal)
    contrast=[]
    for alias,label in [('training','只增加训练稿数'),('equal_code','训练稿数相同，减少代数'),('test_short','只增加测试稿数，H2 训练'),('test_long','只增加测试稿数，H4 训练')]:
        e=at('depth_pairs',label=alias,metric='set')
        contrast.append([label,d(e['mean'],3),interval(e),' / '.join(e[k]for k in ('wins','ties','losses'))])
    q.tbl(342,['比较方式','平均差','配对 95% 区间','胜 / 平 / 负'],contrast,
           [2.3,.9,1.4,1.1],rh=22.2,sz=12.1,hs=11.4)
    z=get('depth_programs')
    assert len(z)==324
    a,b,c=[sum(int(u[k])for u in z)for k in ('late','improves','declines')]
    q.note(465,[depthcomment, f'测试共 {len(z)} 条程序对照记录，{a} 次选中了第 3 或第 4 稿。新题平均分提高 {b} 次，降低 {c} 次。'],58,12.15)
    q.lines(540,['H4 和 H2 的训练稿数相同，tokens 也可能不同。H4 的结果不能直接用来声称超过第 1 页的 SkillOpt。',
        '新增    '+ctext('depth')+'。相同的请求沿用已保存的回答，独立次数按 seed 计算。',
        '复核 1,998 次选稿时发现一处舍入差异。按训练代码的精度复算后全部吻合。所有选稿和成绩保留原样。'],11.65,18.7,muted)

def first_draft(q):
    q.start('19    /    Second draft','同一条 skill，第二稿对新题有帮助吗',
            '这里冻结用 H2 训练得到的三条 skill。先看写完第一稿就停的分数，再允许修改一次。每次都按 design 题选程序。')
    results=[]
    for m in ('start','set','informed',chosen):
        a,b=[at('first_summary',method=m,depth=n) for n in (1,2)]
        g=at('first_pairs',method=m,metric='set')
        details=get('first_programs',method=m)
        assert int(a['n'])==int(b['n'])==6 and len(details)==162 and abs(float(S(m)['set'])-float(b['set']))<1e-7
        improve=sum(int(z['better'])for z in details)
        decline=sum(int(z['worse'])for z in details)
        n=sum(int(z['draft'])==2 for z in details)
        results.append([N[m],d(a['set']),d(b['set']),d(g['mean']),interval(g),str(n),f'{improve} / {decline}'])
    q.tbl(120,['测试时','H1 Set','H2 Set','分差','配对 95% 区间','选第二稿','变好 / 变差'],results,
           [1.33,.9,.9,.82,1.43,.95,1.12],rh=23.7,sz=12.05,hs=11.45,highlight={3})
    q.text(259,'每行有 6 × 3 条 skill × 3 次重写 × 3 个问题 = 162 次选择。右两列统计程序在 40 道新题上的平均分，平手不计入好坏。',11.8,col=muted)
    q.text(287,f'只看 {N[chosen]}    /    给同一份代码更多修改机会',14.05,True,teal)
    q.text(309,'每条细线代表一个 seed，粗线取平均。横轴是最多写几稿。H4 从同一份 H2 继续写，还能保留更早的稿子。',12.1,col=muted)
    data={}
    for key in ('set','gain'):
        data[key]=np.array([[float(at('first_seeds',method=chosen,seed=s,depth=n)[key]) for n in (1,2)]+
                             [float(at('depth_seeds',method='2-36-4',seed=s)[key])] for s in range(91701,91707)])
    for left,label,tag,col,wash in [(L+53,'Set','set',teal,'#9FCFC8'),(L+464,'Gain','gain',steel,'#B3C3D1')]:
        z=data[tag];mean=z.mean(0)
        a=z.min();b=z.max()
        span=max(.04,b-a);lower=a-.10*span;upper=b+.12*span
        def x(u):return left+u*98
        def y(v):return 462-108*(v-lower)/(upper-lower)
        q.tx(left,338,label+'      '+'   /   '.join(d(v,2)for v in mean),12.15,True,col)
        for num in np.linspace(lower,upper,4):
            q.rule(y(num),left,left+294,line,.6)
            q.tx(left-7,y(num)+3,f(num,2 if span<2 else 1),9.5,False,muted,'right')
        c=q.c
        c.saveState()
        c.setLineCap(1)
        for arr,width,tone in [*((v,.95,wash) for v in z),(mean,2.3,col)]:
            c.setLineWidth(width);c.setStrokeColor(HexColor(tone))
            for j in range(2):
                c.line(x((0,1)[j]),H-y(arr[j]),x((1,3)[j]),H-y(arr[j+1]))
        for j,depth in enumerate([1,2,4]):
            c.setFillColor(HexColor(col));c.circle(x(depth-1),H-y(mean[j]),2.45,fill=1,stroke=0)
            q.tx(x(depth-1),478,'H'+str(depth),10.0,False,muted,'center')
        c.restoreState()
    clean=[v for v in get('first_programs',method=chosen)if v['first_failed']==v['retained_failed']=='0']
    a,b=[sum(int(v[k])for v in clean) for k in ('better','worse')]
    q.note(494,[firstcomment,f'Transfer 只看两种预算都运行成功的 {len(clean)} 条记录。允许第二稿后，{a} 条在新题上变好，{b} 条变差，其余持平。'],59,12.35)
    q.text(576,'H1 的结果来自重新运行原本保存的第一稿，没有额外调用模型。H4 的模型用量已计入第 18 页。',11.75,col=muted)
