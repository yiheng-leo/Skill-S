"""The 36-opportunity interim view. The full report will replace the same PDF."""
from routing_report import *
def read_preview():
    out={}
    for a in starts:
        loc=ROOT/'preview36'/a
        src=json.loads((loc/'results.json').read_text())
        assert all(v['opportunities']==36 for v in src['training'].values())
        assert all(v['test_calls']==360 for v in src['test'].values())
        assert set(src['scores'])==set(methods)
        out[a]=src
    return out
def table_rows(data):
    entries=[]
    for a in starts:
        for m in methods:
            row=data[a]['scores'][m]['-100']
            entries.append([a.capitalize(),names[m],f(row['tsp']['set'],3),f(row['cvrp']['set'],3),
                *[f(row['all'][k],3)for k in ('fixed','set','gain')]])
    return entries
def text_delta(data,a):
    def gap(metric):
        s,t=[data[a]['scores'][m]['-100']['all'][metric]for m in methods]
        return '持平' if abs(s-t)<.0005 else ('高 'if s>t else '低 ')+f(abs(s-t),3)
    return a.capitalize()+' start     Skill-S 的 Set score 比 SkillOpt '+gap('set')+'，Gain '+gap('gain')+'。'
def preview_main(q,data,early=True):
    q.start('Early checkpoint    /    Seed 1','36 次评估时的对比，只有第一个 seed',
        '两种起点分别训练。下表比较同一批 80 张新地图上的三条 skill。这里的结果单独报告，最终 189 次评估会使用另一批地图。'if early else
        '这次早期检查只用了 seed 1。它使用单独的 80 张地图，不能把本页与后面的 189 次结果相减来估计训练增加带来的影响。')
    q.sub(131,'每一行是一个 set。各列分数越高越好')
    q.tbl(145,['Start','Method','TSP','CVRP','Fixed','Set score','Gain'],table_rows(data),
        [125,127,99,99,102,130,112],rh=27,sz=12.6,left=2)
    q.note(297,[text_delta(data,a) for a in starts],62,12.6)
    q.sub(390,'怎样算这三个分数')
    q.lines(413,[
        '每张图上，先算每条 skill 三次独立搜索的平均分。再比较三条均分，不能直接拿 9 次结果里的最高分。',
        'Fixed    对于同一个问题，只用平均表现最好的一条 skill 做完 40 张图。TSP 和 CVRP 可以各选一条。',
        'Set score    看完分数后，每张图都可以选表现最好的一条。TSP 和 CVRP 两列也是按这个规则计算。',
        'Gain    Set score 减去 Fixed。它表示允许换 skill 最多能多拿多少分。还需要看换一份实现后，收益能否保留。'],12.5,21)
    q.lines(524,['分数 = 100 × (参考路线长度 / 实际路线长度 − 1)。参考算法选距离最近的可行节点。0 分表示打平。无效结果计 −100 分。',
                  '两种起点各只有一次训练。这次小规模结果无法判断换一个 seed 后，哪边还会领先。'],11.95,20,muted)
def check_page(q,data):
    q.start('Early checkpoint    /    Checks','如果重写程序，互补收益还能保留多少','一条 skill 会让 agent 从头搜索三次。用其中两次在每张图上选 skill，再用第三次打分。轮流留出三次，取平均。')
    rows=[];cost=[]
    for a in starts:
        for m in methods:
            trial=data[a]
            z=trial['scores'][m]['-100']['all']
            rows.append([a.capitalize(),names[m],f(z['gain'],3),d(z['held_gain'],3),f(z['blind'],3),str(z['failures'])+'/720',
                         f(trial['scores'][m]['0']['all']['set'],3)])
            c=trial['training'][m];readout=trial['test'][m]
            cost.append([a.capitalize(),names[m],f"{c['actual']}/36",str(c['writer_calls']),str(c['inner_calls']),f"{c['tokens']:,}",f"{readout['test_tokens']:,}"])
    q.tbl(121,['Start','Method','Gain','Held gain','Blind','失败次数','Set，失败计 0'],rows,[108,110,88,124,96,122,146],rh=24,sz=11.8,hs=11.3,left=2)
    q.lines(266,['Held gain 会对比两种选法，一种每张图可以换 skill，一种同一问题固定用一条。两种都用第三次打分，所以差值可以为负。',
                  'Blind 只在 12 张 selection 地图上选一条 skill，然后做同一问题的 40 张 test 地图。选的时候没看到这些 test 分数。',
                  '失败次数统计 3 条 skill 各 3 个程序在 80 张图上的结果。最后一列把相同的失败改计 0 分，没有重新训练。'],12.05,19)
    held0=data['detailed']['scores']['opt']['0']['all']['held_gain']
    assert data['detailed']['scores']['opt']['-100']['all']['failures']==24
    q.small(324,f'Detailed 中 SkillOpt 的 24 次失败来自同一份 TSP 程序的 3 批超时。若失败计 0，Held Gain 会变成 {d(held0,3)}。')
    q.sub(347,'每组都给 36 次机会，实际消耗分开记录')
    q.tbl(357,['Start','Method','实际评估','改 skill 调用','写代码调用','Train tokens','Test tokens'],cost,
        [105,111,101,112,110,132,123],rh=23.5,sz=11.7,hs=11.25,left=2)
    q.lines(500,['Skill-S 在初始化之后训练了 3 代，累计 12 条候选，每条独立评估 3 次。SkillOpt 三条训练线各跑 4 个 epochs，各有 12 次机会。',
                  '两边共用的起始搜索分别计给双方。训练与测试都统计输入和输出。每个 set 的 test 重新产生 360 稿。',
                  '用时受程序复杂度影响。慢程序在同一批最多 8 张地图上超过 12 秒，整批计为失败。网络重试不记作解题失败。'],11.8,20,muted)
def main():
    data=read_preview()
    q=RoutingDoc()
    q.c.setTitle('Skill-S and SkillOpt  |  Interim 36-opportunity comparison')
    q.c.setSubject('Seed 91801, two single-skill starts, separate 80-map early test')
    def interim(topic,title,subtitle):
        if q.n:q.c.showPage()
        q.n+=1;q.rect(0,0,W,4,teal)
        q.tx(L,32,'SKILL-S     /     '+topic.upper(),10.6,True,teal)
        q.tx(R,32,'TSP    +    CVRP       /       H20',10.5,True,muted,'right')
        q.tx(L,70,title,23,True,w=span)
        q.tx(L,97,subtitle,13,False,muted,w=span)
        q.rule(589);q.tx(L,607,'Interim result    /    Seed 91801    /    36 opportunities per method and starter    /    80 separate test maps',10,False,muted)
        q.tx(R,607,f'{q.n:02d}',10.5,True,teal,'right')
        q.c.bookmarkPage('s'+str(q.n));q.c.addOutlineEntry(topic,'s'+str(q.n))
    q.start=interim
    preview_main(q,data)
    check_page(q,data)
    assert not (DATA/'contrasts.csv').exists()
    q.finalize(DEST)
    for r in table_rows(data):print(*r)
    for a in starts:
        for m in methods:
            z=data[a]['scores'][m]['-100']['all']
            print(a,m,'Held',pts(z['held_gain']),'Blind',f(z['blind'],3),'Fails',z['failures'])
if __name__=='__main__':main()
