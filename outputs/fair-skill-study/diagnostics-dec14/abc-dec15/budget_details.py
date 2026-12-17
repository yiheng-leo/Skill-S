"""Interpret the 144-opportunity secondary endpoint with its pre-specified penalty intact."""
from report_tools import *
def compare(q):
    def pull(t,**kw):
        return [r for r in load(t) if r['budget']=='144' and all(str(v)==r[k] for k,v in kw.items())]
    def get(t,**kw):
        a=pull(t,**kw)
        assert len(a)==1
        return a[0]
    def contrast(metric,cohort='all',first='set'):
        return get('paired',metric=metric,first=first,second='opt',cohort=cohort)
    def interval(r):return f"[{d(r['lo'])}, {d(r['hi'])}]"
    main=contrast('set')
    gs=contrast('gain')
    assert int(main['wins'])==int(main['losses'])==3
    q.start('B    /    The closest result','144 次时，Skill-S 的平均分高了 0.21，能算赢吗',
       '6 个 seeds 各赢 3 个。Skill-S 减 SkillOpt 的 Set 差为 '+d(main['mean'],3)+'，配对 95% 区间 '+interval(main)+'。')
    q.text(132,'1    逐个问题看，领先来自 bin packing',14.25,True,teal)
    rows=[]
    for fml,label in [('tsp','TSP'),('cvrp','CVRP'),('bp','Bin packing')]:
        a,b=[get('summary',method=k)[fml+'_set'] for k in ('set','opt')]
        counts=[sum(int(r['failed_programs'])for r in pull('family',problem=fml,method=m))for m in ('set','opt')]
        rows.append([label,d(a,3),d(b,3),d(float(a)-float(b),3),*[str(x)+' / 54'for x in counts]])
    q.tbl(147,['Set','Skill-S','SkillOpt','前者减后者','失败   Skill-S','失败   SkillOpt'],rows,[1.12,.9,1,.99,1.14,1.2],
          rh=24.9,hs=11.6,sz=12.42,highlight={2})
    q.lines(268,[
       'bin packing 两边的分数都低于 Best Fit。Skill-S 在这里少丢了 4.03 分，抵消了两个 routing 问题上的差距。',
       '6 个 seeds 各有 3 条 skill，每条独立实现 3 次，所以每个问题共 54 份程序。只要有一道测试题出错就记 1 份。'],12.45,19.5)
    q.text(322,'2    失败如何计分，会改变谁的平均分更高',14.25,True,teal)
    rows=[]
    for p,label in [('-100.0','失败 -100    原设定'),('-25.0','失败 -25'),('0.0','失败按 0 分算'),('ref','按训练分数换回参考')]:
        def stat(k):
            if p=='ref':return float(get('exploratory_fallback_summary',method=k)['guarded_set'])
            data=pull('failure_penalties',method=k,penalty=p)
            assert len(data)==6
            return st.fmean(float(v['set']) for v in data)
        x,y=[stat(k)for k in ('set','opt')]
        rows.append([label,d(x,3),d(y,3),d(x-y,3)])
    assert float(rows[0][-1])>0 and float(rows[1][-1])<0
    q.tbl(338,['检查方法','Skill-S Set','SkillOpt Set','前者减后者'],rows,[1.83,1.06,1.16,1.12],
          rh=22.9,sz=12.12,hs=11.35,highlight={0})
    q.lines(475,[
       '后三行只做补充检查，训练结果全部固定。最后一行根据 design 分数决定是否换程序，具体规则见下页。',
       f"前三个 seeds 的 Set 差为 {d(contrast('set','prior')['mean'])}，后三个为 {d(contrast('set','new')['mean'])}。改变 seed，均分领先的一方也会变。"],12.4,19.6,muted)
    q.note(512,[f"原 Gain 的差值为 {d(gs['mean'],3)}，95% 区间 {interval(gs)}。用两次挑赢家、第三次再比，Gain 差变成 {d(contrast('held_gain')['mean'],3)}。",
                '原设定下，少出错有实际价值。现有结果还不能说明 Skill-S 发现了更稳定的互补分工。'],59,12.45)

