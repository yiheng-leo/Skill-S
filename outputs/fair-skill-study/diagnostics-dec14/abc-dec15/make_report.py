"""Build the bilingual ABC report. Never permit incomplete runs into output/pdf."""
from report_tools import *
import sys,json,hashlib
from functools import lru_cache
import case_page,route_page,budget_details
B=(36,72,144)
SEEDS=(91501,91502,91503,91601,91602,91603)
ARM={'set':'Skill-S','opt':'SkillOpt','start':'S0 x 3','wide':'Skill-S, P = 6',
     'same':'同一条训练后 skill x 3','match':'一起选 3 条','top':'单条得分前 3','random':'独立提案','raw':'按原始平均分选 3 条'}
PRE='--layout' in sys.argv
@lru_cache(None)
def tbl(n):return load(n)
def find(name,**where):
    return [r for r in tbl(name)if all(str(t)==r[k] for k,t in where.items())]
def only(name,**where):
    a=find(name,**where);assert len(a)==1,(name,where,len(a));return a[0]
def score(k,b=36):return only('summary',budget=b,method=k)
def mean(name,col,**where):
    return st.fmean(float(v[col])for v in find(name,**where))
def diff(x='gain',b=36,a='set',h='opt',co='all'):
    return only('paired',budget=b,cohort=co,first=a,second=h,metric=x)
def rn(t,metric,k='set',b=36):return sum(int(row[metric])for row in find(t,method=k,budget=b))
def ranged(r,typ=''):
    if not r[typ+'lo']:return 'n/a'
    return f"[{d(r[typ+'lo'])}, {d(r[typ+'hi'])}]"
def costs(k,b):
    return {v:rn('resources',v,k,b)for v in ['train_tokens','test_tokens','tokens','train_draws','train_calls','train_operator_tokens','train_texts','calls','allocated']}
def metric_row(k,fields,b=36,label=None):
    r=score(k,b)
    return [label or ARM[k]]+[f(r[key],3) for key in fields]
def profile(q):
    g=diff();u=diff('set')
    low=float(g['mean'])<0
    assert not low and float(u['mean'])<0 and float(g['lo'])<0<float(g['hi'])
    title='36 次机会下，Skill-S 平均分较低，互补优势尚不确定'
    q.start('A    /    Primary comparison',title,
       '同一条初始 skill，同一批题。训练后只保留文字，让 agent 从头写代码。每种方法交出 3 条 skill。')
    fields=('tsp_set','cvrp_set','bp_set','fixed','set','gain')
    rows=[metric_row(k,fields)for k in ('start','opt','set')]
    q.tbl(128,['方法','TSP','CVRP','Bin packing','Fixed','Set score','Gain'],rows,
          [1.3,1,1,1.28,.94,1.08,.96],rh=31,highlight={2},sz=13.2,hs=12.4)
    q.text(272,'0 分等于参考 heuristic。S0 x 3 是把同一条初始文字用三次。前三个数字是各问题的 Set score。',12.3,col=muted)
    q.text(305,'如何读这张表',15.1,True,teal)
    q.lines(329,[
       '先拿 CVRP 的 40 道题举例。每条 skill 独立搜 3 次，得到 3 个 heuristic。每张地图先给每条 skill 算三次平均分。',
       'Fixed     在这 40 张地图上，总用平均分最高的那一条。TSP 和 bin packing 各自也能选一条。',
       'Set         允许每张地图用得分最高的一条，再对全部地图取平均。这两种选法都需要先看到测试分数。',
       'Gain      Set 减 Fixed。它衡量在同一个问题内部，允许逐题换 skill 能多拿多少分。三个问题各占三分之一。'],12.85,21)
    q.note(418,[
        f"Skill-S 减 SkillOpt，Set 相差 {d(u['mean'],3)} 分，Gain 相差 {d(g['mean'],3)} 分。Skill-S 的 Gain 在 {g['wins']} 个 seed 更高。",
        f"Skill-S 的 Fixed 更低，也会放大 Gain。差值的 95% 区间为 {ranged(g)}。"+('区间包含 0。' if float(g['lo'])<=0<=float(g['hi'])else '这是在固定测试题上得到的估计。')],65,12.85)
    q.lines(511,[
       '36 和 72 次时，SkillOpt 的 Set 更高。144 次时 Skill-S 高 0.21 分。第 8 页解释为什么这还不能算稳定胜出。',
       '6 个 seeds 都用了同样的 120 道新题。91501 至 91503 复用已核对的短程训练记录，91601 至 91603 为新训练。',
       '分数 = 100 × (参考成本 / 实际成本 - 1)。路线用最近可行点作参考，bin packing 用 Best Fit。失败记 -100。'],12.2,21,muted)
def training(q):
    q.start('B    /    Training trajectory','训练过程中，保留的 set 有没有进步',
       '图上每个点都重新计算当时保留的三条 skill 的 Set score。曲线可以下跌，也没有做平滑处理。')
    q.image(OUT/'Skill-S-ABC-curves.png',L-9,118,span+18)
    def step(k,t,col='selection_set'):
        r=find('paths',method=k,budget=t)
        if k=='opt':r=[v for v in r if v['horizon']=='144']
        assert len(r)==6
        return st.fmean(float(v[col])for v in r)
    q.text(418,'6 个 seeds 的平均分    /    三个问题合在一起',14.2,True,teal)
    steps=[6,36,72,108,144]
    rows=[[ARM[k]]+[f(step(k,t))for t in steps] for k in ('set','opt')]
    q.tbl(432,['训练中的 selection']+[str(t)+' 次' for t in steps],rows,[1.9,1,1,1,1,1],rh=24.7,sz=12.45,hs=11.8)
    q.lines(524,[
       '阴影是 6 个 seeds 的平均分上下各 1 个样本标准差，含训练和写代码的波动。三个小图的纵轴刻度不同。',
       '图和表都来自 144 次的长训练。第 1 页的 SkillOpt 则单独训练 4 epochs，到 36 次就结束。',
       '右图接近 0 表示接近 Best Fit。12 道 selection 题中，仅 3 道证实 Best Fit 已达最低箱数。',
       '剩下 9 道题，预先知道所有物品时可以做得更好。实际 agent 看不到未来物品，能否省下这些箱子仍待验证。'],11.95,16.8,muted)
def progress(q):
    q.start('B    /    New instances, saved programs','多训练几代，进步主要来自哪里',
        '每个阶段都取当时保留的代码，跑同一批额外的 120 道题。它们从未用于训练，也和第 1 页的 120 道测试题分开。')
    q.image(OUT/'Skill-S-ABC-seeds.png',L-9,116,span+18)
    q.text(412,'只看 Skill-S    /    新题的 Set 变化 = 固定用一条的分数变化 + 逐题换 skill 的额外收益变化',13.5,True,teal)
    rows=[]
    for a,b in [(6,36),(36,72),(72,144)]:
        g={key:only('growth',method='set',panel='progress',lower=a,upper=b,metric=key)
           for key in ('set','fixed','gain')}
        v=g['set']
        rows.append([f'{a} 到 {b} 次',f(v['start'])+' 到 '+f(v['end'])]+
                    [d(g[key]['change'],3)for key in ('set','fixed','gain')]+
                    [' / '.join(v[j]for j in ('up','flat','down'))])
    q.tbl(426,['评估机会','Set 起点到终点','Set 变化','Fixed 变化','Gain 变化','Set 升 / 平 / 降'],rows,
          [1.06,1.39,1,1.04,1,1.26],rh=24.4,sz=12.4,hs=11.6)
    v,w=[only('alignment',axis='opportunities',level=144,method=m)for m in ('set','opt')]
    q.lines(543,[
       f"到第 23 代，新题上的 Skill-S 和 SkillOpt 分别得 {f(v['progress_set'],2)} 和 {f(w['progress_set'],2)} 分。两者的 Gain 接近，分别为 {f(v['progress_gain'],3)} 和 {f(w['progress_gain'],3)}。",
       "两者的差距主要在 Fixed。也就是说，即使每个问题都只保留一条最合适的 skill，SkillOpt 仍有优势。",
       "这次保留原来的程序。要判断同一段文字能否稳定指导 agent，还需要从头写代码再测，见第 7 页。"],11.85,17.3,muted)
def token(q):
    q.start('B    /    Tokens','同样多的评估机会，花了多少 tokens',
       '图的横轴用训练 tokens，采用对数刻度。每条细线是一轮训练。粗线只画该方法 6 个 seeds 都实际覆盖的范围。')
    q.image(OUT/'Skill-S-ABC-tokens.png',L-9,113,span+18)
    actions=[r for r in tbl('alignment')if r['axis']=='tokens']
    lo=min(int(r['level'])for r in actions);hi=max(int(r['level'])for r in actions)
    def end(k):return only('alignment',axis='tokens',level=hi,method=k)
    a,b=[end(k)for k in ('set','opt')]
    q.text(410,f'两边都覆盖的区间是 {lo:,} 到 {hi:,} 个训练 tokens。每个 seed 取预算内最后一个完整记录。',12.8,True,teal)
    q.lines(434,[
       f"在共同上限，Skill-S 平均走了 {f(a['budget'],1)} 次机会，SkillOpt 为 {f(b['budget'],1)} 次。沿用当时的代码去做另一批 120 道题，",
       f"Set 为 {f(a['progress_set'])} 和 {f(b['progress_set'])}，Gain 为 {f(a['progress_gain'])} 和 {f(b['progress_gain'])}。最后记录实际用了 {int(float(a['train_tokens'])):,} 和 {int(float(b['train_tokens'])):,} tokens，后者剩余额度较多。"],12.8,20)
    ss,so=[costs(k,36)for k in ('set','opt')]
    pct=100*(1-ss['train_tokens']/so['train_tokens'])
    q.note(475,[f"主实验按 36 次机会比较。6 个 seeds 合计，Skill-S 训练用了 {M(ss['train_tokens'])} tokens，SkillOpt 用了 {M(so['train_tokens'])}。",
        f"Skill-S 训练少用 {f(pct,1)}%。这两套预算回答的问题不同。按 tokens 截断的结果只能比较已有代码。"],58,12.6)
    q.link(L,561,'GraphSkillEvo, Fig. 3','https://arxiv.org/pdf/2609.21749#page=7')
    q.tx(L+142,561,'借鉴该图的横轴。原文说明曲线取三次平均，未明确规定阴影的统计含义。',11.6,False,muted,w=span-142)
def endpoints(q):
    q.start('B    /    Fresh implementations','延长训练后，重新写代码再比较',
       '每个预算都用同样的 120 道新题。训练结束时锁定 skill。测试分数不会反馈给下一轮训练。')
    q.image(TMP/'held.png',L-9,111,span+18)
    head=['预算','Skill-S Set','SkillOpt Set','Skill-S Gain','SkillOpt Gain','Gain 差','95% 区间']
    data=[[str(b)]+[f(score(k,b)[z],3)for z in ('set','gain')for k in ('set','opt')]+[d(diff('gain',b)['mean'],3),ranged(diff('gain',b))]for b in B]
    q.tbl(402,head,data,[.65,1.12,1.22,1.19,1.31,.82,1.58],rh=25.3,sz=12.2,hs=11.35,highlight={0})
    q.lines(528,[
       '纵轴是 Skill-S 减 SkillOpt。每个点代表一个 seed，菱形是平均。右图用两份程序选 skill，留出第三份评估。',
       '72 次时，Skill-S 的 Set 在 6 个 seeds 中输了 5 次。原 Gain 高 0.30 分，换到留出的程序后反而低 1.04 分。',
       '表格是配对 t 区间，只反映这批固定题在 6 个 seeds 下的差异。加倍预算沿用相同 seeds，不能算作新的独立证据。'],12.05,18.8,muted)


def issue(q):
    q.start('B    /    Reusing code versus rewriting it','换一批题，还是换一份代码，影响更大',
            '先把训练选出的三条 skill 固定。每条都只取一次独立搜索得到的程序。这里比较的是程序能否复现原来的效果。')
    rows=[]
    for b in B:
        for method in ('set','opt'):
            items=find('transfer',budget=b,method=method)
            if not PRE:assert len(items)==6
            v=[st.fmean(float(r[k])for r in items) if items else 0.
               for k in ('train_matched_set','replay_matched_set','fresh_matched_set')]
            rows.append([ARM[method],str(b),*[d(x,2)for x in v],d(v[1]-v[0],2),d(v[2]-v[0],2)])
    q.tbl(121,['方法','预算','原代码原题','原代码新题','新代码原题','换题影响','换代码影响'],rows,
        [1.12,.68,1.2,1.22,1.24,1,1.14],rh=25.6,hs=11.75,sz=12.15,highlight={0,1})
    q.lines(324,[
       '原题是 36 道 selection 题。新题是独立的 120 道 progress 题。后两列都减去第一列分数。',
       '每次从三个位置各拿一份程序，逐题取最高分。把所有拿法算一遍再取平均，避免一方能多拿几份程序。',
       '第 1 页是每条 skill 先平均 3 次再挑赢家。这里先挑赢家，所以数值不能跟第 1 页直接比较。'],12.4,19.3,muted)
    q.text(401,'为什么同一段 skill 文字，重新写代码后可能掉分',14.5,True,teal)
    vals=[rn('failure_counts','no_program',k)for k in ['set','opt']]
    q.lines(427,[
        f'36 次预算下，两边各有 162 次测试程序搜索。其中 Skill-S 有 {vals[0]} 次、SkillOpt 有 {vals[1]} 次在两稿后仍没有能用的程序。',
        '例如，某些 TSP 程序要求当前城市还在未访问列表里。走到第二座城市时，这个检查就把合法输入当成错误。',
        '还有一些 bin packing 程序返回无穷大。评分器要求每个 bin 都有有限的数字分数。'],12.45,20)
    guard=[only('exploratory_fallback_summary',method=k,budget=36) for k in ('set','opt')]
    q.note(494,[
       '补充检查    如果程序在 28 道 design 题中出错或平均分低于 0，就给该问题换回参考 heuristic。',
       f"按第 1 页算法，Skill-S 的 Set 变为 {f(guard[0]['guarded_set'],3)}，SkillOpt 为 {f(guard[1]['guarded_set'],3)}。这是查看早期结果后加的检查，保留原来主结果。"],61,12.1)
    q.text(570,'训练选出的程序可能本来就偏高。重写后掉分包括这种选择偏差，还可能包括 agent 对同一条规则的不同实现。',11.7,col=muted)


def controls(q):
    q.start('C    /    Controlled comparisons','把“怎么提案”和“怎么选”分开看',
       '下面每一行都用相同预算下的两种方法相减。若要支持互补性的解释，要同时看 Set、Gain 和重新写代码后的表现。')
    pairs=[('P = 6 减 P = 3','wide','set'),('进化提案 减 独立提案','set','random'),
           ('一起选 减 单条排名','match','top'),('三条组合 减 重复一条','set','same')]
    h=['前者减后者','Set 差','Gain 差','再写一次的 Gain 差','Gain 胜 / 平 / 负']
    table=[]
    for label,a,b in pairs:
        g=diff('gain',36,a,b)
        table.append([label]+[d(diff(v,36,a,b)['mean'],3)for v in ('set','gain','held_gain')]+[' / '.join(g[y]for y in ('wins','ties','losses'))])
    q.text(135,'主预算    /    每个 seed 有 36 次机会',14.7,True,teal)
    q.tbl(150,h,table,[2.05,.88,.86,1.6,1.3],rh=27.8,sz=12.5,hs=11.7)
    q.lines(317,[
      'P = 6     每代保留 3 个主力和 3 个候补，再随机抽 3 条作为父代。每代仍提 3 条，最后也只交 3 条。',
      '提案       独立提案每次只看起点 S0 和任务接口。两组用同一套互补选择规则，区别包括父代、反馈和提示词。',
      '选择       先锁定 Skill-S 提过的所有不同文本。两组选自同一批候选，比较一起选 3 条和按单条表现取前 3 条。',
      '重复       用训练中保留下来、单条得分最高的文字占满 3 个位置。每个位置都让 agent 独立写代码。'],12.7,21)
    q.text(426,'加大预算后，方向是否一致',14.7,True,teal)
    rows=[]
    for b in B:
        rows.append([str(b)+' 次']+[d(diff('gain',b,a,h)['mean'],3) for _,a,h in pairs])
    q.tbl(440,['Gain 差','P = 6 减 3','进化减独立','一起选减排名','组合减重复'],rows,[1,1,1.13,1.2,1.16],
          rh=23.3,sz=11.95,hs=11.3)
    q.text(560,'36、72 次时，一起选的 Set 和 Gain 都低于单条排名。144 次时两者反过来，Set 高 2.13，Gain 高 0.66。',11.8,col=muted)
def consistency(q):
    q.start('C    /    Repeating the search','换一个实现，原来选对的 skill 还会赢吗',
      '用两次搜索的分数给每道题挑一条 skill，同时给整个问题选一条固定 skill。把两种选择都放在第三份代码上比较。')
    table=[]
    for k in ['start','same','opt','set']:
        v=only('repeatability_summary',method=k,budget=36)
        z=score(k)
        assert abs(float(z['held_gain'])-float(v['held_gain']))<1e-6
        table.append([ARM[k],f(z['gain'],3),f(v['help'],3),f(v['harm'],3),d(v['held_gain'],3),d(v['held_gain_valid'],3)])
    q.tbl(125,['36 次预算','原 Gain','换对赚分','换错丢分','净 Gain','不计失败贡献'],table,
          [2.15,.95,1,1,1,1.3],rh=27.2,sz=12.3,hs=11.6,highlight={3})
    q.lines(286,[
       '净 Gain = 换对赚分 - 换错丢分。两列都对全部题取平均。最右列把任一选中程序出错时的差值改记 0，分母不变。',
       '前两行各自只有一种文字。如果多写几份代码就能拿到原 Gain，只看原 Gain 就很难判断分工是否来自 skill。'],12.9,21)
    q.text(343,'再做一个检查    /    起点 S0 一个字都不改，多评几次，Gain 还会出现吗',14.3,True,teal)
    a=only('noise_summary',subset='all',problem='total',k=1)
    h=only('noise_summary',subset='valid',problem='total',k=1)
    assert int(a['source'])==186 and int(h['source'])==144
    q.lines(366,[
        '在独立提案组的前 36 个候选中，6 个 seeds 共留下 186 次 S0 的独立实现。我们按 seed 把旧记录抽到三个位置。',
        '只用 36 道 selection 题。每个位置先平均指定次数，再逐题挑赢家。每个位置另留一次独立实现，检查赢家是否仍好。'],12.5,19)
    items=[]
    for k in (1,2,3,4):
        er,clean=[only('noise_summary',subset=v,problem='total',k=k)for v in ('all','valid')]
        items.append([str(k)+' 次',d(er['gain']),d(er['held_gain']),d(clean['gain']),d(clean['held_gain'])])
    q.tbl(401,['每个位置平均','全部记录 Gain','留出验证','只保留有效记录 Gain','留出验证'],items,
          [1.15,1.28,1,1.6,1],rh=22,sz=11.9,hs=11.1,highlight={2})
    q.lines(536,[
        '去掉含失败的记录后仍有 144 次。即使文字相同、没有程序报错，平均 3 次后的 Gain 也有 0.68，换代码后接近 0。',
        '每个 seed 随机分组 6,000 次来估算平均值，实际仍只有 6 个 seeds。这里只测 S0，不能把 0.68 从所有结果里减去。'],12.0,19.5,muted)

def details(q):
    q.start('Checks    /    What the results support','预算、失败和看不到测试成绩时的选择',
     '各行按 6 个 seeds 合计，末列为平均分。Blind 只用每个问题 12 道 selection 题选定一条，随后固定解该问题的 40 道新题。')
    rows=[]
    for b in B:
        for k in ('set','opt'):
            e=costs(k,b);v=score(k,b)
            rows.append([ARM[k]+'   '+str(b),str(e['train_draws'])+' / '+str(e['allocated']),f"{e['train_calls']:,}",
                         M(e['train_tokens']),M(e['test_tokens']),str(v['failed_programs'])+' / 162',f(v['blind'],3)])
    q.tbl(126,['方法和预算','实际训练次数','训练 calls','训练 tokens','测试 tokens','失败代码','Blind'],rows,
        [1.37,1.3,1,1.21,1.18,1.04,.8],rh=24.7,sz=11.8,hs=11.15)
    q.lines(322,[
      'M 表示百万。含共享记录，不能逐行相加当账单。缓存复用和没有新提案都占用机会。例如 72 次时有 1 次无新内容。',
      '一行有 6 × 3 × 3 × 3 = 162 个测试程序，任何一道题出错就记一次失败程序。每行测试最多 324 次模型调用。'],12.35,20,muted)
    g=diff(); gs=diff('gain',36,'actual','opt')
    prior,new=[diff('gain',co=l)['mean'] for l in ('prior','new')]
    phys=tbl('physical_new')
    cost=sum(int(r['tokens']) for r in phys)
    calls=sum(int(r['calls']) for r in phys)
    q.text(379,'36 次主实验的复核',14.8,True,teal)
    aa=costs('actual',36)['train_draws'];oo=costs('opt',36)['train_draws']
    q.lines(404,[
        f"只看前三个 seeds，Skill-S 减 SkillOpt 的 Gain 是 {d(prior,3)}。只看三个新增 seeds，差值是 {d(new,3)}。",
        f"按实际次数重新配对。每个 seed 让 Skill-S 用不超过对方的最大偶数次，合计 {aa} 对 {oo}，Gain 差为 {d(gs['mean'],3)}。",
        f"同时重抽 seeds 和各类题目 10,000 次，主实验 Gain 差的中间 95% 范围为 {ranged(g,'crossed_')}。",
        f"所有实验本轮共收到 {calls:,} 次有计量的回复，合计 {cost:,} tokens。已扣除历史复用，未计量的网络错误无法定价。"],12.4,20.2)
    a=sum(int(r['writer_calls'])for r in tbl('writer_context')if r['method']=='set')
    h=sum(int(r['writer_calls'])for r in tbl('writer_context')if r['method']=='opt')
    code_total=sum(int(r['verified_coding_calls'])for r in tbl('writer_context'))
    assert a==102 and h==1288 and code_total==2550
    q.note(491,[f'36 次预算下，写代码的 {code_total:,} 次请求都有完整任务规则。写 skill 时，Skill-S 的 {a} 次请求也都有这份规则。',
                f'SkillOpt 的 {h:,} 次优化请求中没有完整原文。它能看任务标签和部分代码记录。这个信息差可能影响比较。'],59,12.35)
    q.text(570,'Blind 是按问题预选。我们还没有证明 agent 能在看到结果前为每道题选对 skill。新改法要用新题和新 seeds 验证。',11.75,col=muted)
def guidance(q):
    q.start('Design    /    Starting skills','为什么上一份报告里 Skill-S 赢了',
            '先看以前的测试结果。下表每行都给两种方法 36 次评估机会。每一行中的两种方法从同样的文字出发。')
    q.text(129,'前两列说明训练开始时已经提供了什么。后面的分数都来自重新写的代码。',13.45,True,teal)
    table=[]
    for label,k in [('三条详细 skill','three'),('只给详细的 A','A-strict'),('一条简单 skill','simple'),('只写目标','minimal')]:
        u,s,o=[only('earlier_starts',starter=k,method=a)for a in ('initial','set','opt')]
        table.append([label,u['n']]+[f(t['set'],3)for t in (u,s,o)]+
            [d(float(s[t])-float(o[t]),3)for t in ('set','gain')])
    q.tbl(145,['历史起点','Seeds','不训练','Skill-S','SkillOpt','Set 差','Gain 差'],table,
           [1.69,.65,.89,.89,.89,.88,.87],rh=25.8,sz=12.45,hs=11.9,highlight={0})
    q.lines(296,[
       '前三个分数是 Set。差值均为 Skill-S 减 SkillOpt。第一行是旧报告的结果。那套初始 skill 本身就有 9.310 分。',
       '后三行属于另一次实验，每个 seed 内用相同测试题。A 就是第一行的第一条，明确要求尝试每个起点并模拟后续路线。',
       '简单版只要求眼前代价低、保留后续选择。这也是本次实验的起点。第一行和后三行还换过 seeds 和测试题。',
       '旧实验里 Skill-S 的样本均分较高。能否从简单提示出发，自己找到同样好的规则，要单独验证。'],12.25,18.2)
    q.text(388,'在本次主实验里，两个方法实际尝试了多少种文字',14.55,True,teal)
    stats=[]
    for k in ('set','opt'):
        char=mean('text_and_code','export_mean_chars',method=k,budget=36)
        stats.append([ARM[k]]+[str(rn('text_and_code',x,k))for x in ('train_draws','evaluated_unique_texts')]+[f'{char:,.0f}']+
                     [str(rn('text_and_code',x,k))+' / 18'for x in ('export_over_4400','export_abbreviations')])
    q.tbl(402,['方法','实际评估','不同文本','平均字符数','超过 4,400 字符','写出问题缩写'],stats,
          [1,1,.98,1.21,1.38,1.25],rh=25.2,sz=12.45,hs=11.6)
    copies=rn('proposal_summary','copies')
    rej=rn('proposal_summary','name_or_heading')
    q.lines(501,[
        '36 次机会，6 个 seeds。不同文本在每个 seed 内去重后相加。右边三列只看最终保留的 18 条文字。',
        f'Skill-S 每个候选评两次。102 次编辑有 {copies} 次保留了父代原文，其中 {rej} 次触发任务名称或标题检查。',
        'Skill-S 限制 350 至 4,400 字符，替换部分最多 270 词。SkillOpt 用自己的编辑器，允许更长更具体的文字。',
        '这些差别提示下一步可单独测试编辑限制。现在还无法确定哪一项导致了分数差。'],12.1,18.2,muted)
def validate():
    assert len(tbl('summary'))==30 and all(int(r['n'])==6 for r in tbl('summary'))
    assert len(tbl('scores'))==180 and len(tbl('family'))==540
    assert len(tbl('paths'))==684 and all(r['progress_set'] for r in tbl('paths'))
    assert len(tbl('growth'))==156 and len(tbl('regroup'))==360
    assert len(tbl('packing_bounds'))==120 and all(r['exact']=='1'for r in tbl('packing_bounds'))
    assert sum(int(r['best_fit_optimal'])for r in find('packing_bounds',panel='selection'))==3
    g=only('growth',method='set',panel='progress',lower=36,upper=72,metric='set')
    assert int(g['up'])==5 and int(g['flat'])==1 and round(float(g['change']),2)==1.19
    assert all(r['unassigned']=='0'for r in tbl('physical_new'))
    assert len(tbl('repeatability_summary'))==30
    for b in B:
        for k in ('set','opt','start','same','actual','match','raw','top','random','wide'):
            q=score(k,b)
            assert abs(float(q['set'])-float(q['fixed'])-float(q['gain']))<1e-7
            assert abs(float(q['set'])-sum(float(q[t+'_set'])for t in ['tsp','cvrp','bp'])/3)<1e-7
            assert all(abs(float(q[key])-mean('scores',key,method=k,budget=b))<1e-7 for key in ('gain','set','blind','held_gain'))
            assert sorted(int(r['seed']) for r in find('scores',method=k,budget=b))==list(SEEDS)
    assert json.loads((HERE/'tables'/'audit.json').read_text())['new_receipts']==sum(int(r['calls'])for r in tbl('physical_new'))
    assert diff()['crossed_lo'] and diff()['crossed_hi']
    assert all(costs('set',b)['train_draws']==6*b for b in B)
if __name__=='__main__':
    doc=Doc()
    if not PRE:validate()
    pages=[profile,setting,guidance,training,progress,token,endpoints,budget_details.compare,issue,controls,case_page.show,consistency,route_page.crossings,details]
    for sec in pages:
        if PRE and sec.__name__ not in sys.argv:continue
        sec(doc)
    doc.finalize(TMP/'layout.pdf' if PRE else PDF)

