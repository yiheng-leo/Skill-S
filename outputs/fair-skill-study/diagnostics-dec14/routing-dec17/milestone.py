"""Produce an interim readout only for complete, verified seed pairs. No model calls."""
from routing_report import *
from quick_report import read_preview,preview_main,check_page
from statistics import fmean
import hashlib
def read(p):return json.loads(p.read_text())
def scores(arms,scope,a,m):
    key=m+'-'+str(arms[a]['plans'][scope][m])
    return arms[a]['table']['scores'][key]
def load_pair(k):
    arms={}
    for a in starts:
        path=ROOT/'runs'/str(k+91800)/a
        st=read(path/'audit.json')
        assert st['passed']
        frozen=read(path/'freeze.json')
        rows=read(path/'results.json')
        costs={}
        for b,vers in frozen['plans'].items():
            for m,idx in vers.items():
                key=m+'-'+str(idx)
                q=read(path/'checkpoints'/f'{m}-{idx:03d}.json')
                assert q['docs']==frozen['docs'][key]
                c=q['cost']
                assert c['opportunities']==idx*9 and c['actual']*40==c['inner_calls']
                assert c['seed']==91800+k
                assert rows['test_cost'][key]['test_calls']==360
                assert abs(rows['scores'][key]['-100']['all']['gain']-
                    (rows['scores'][key]['-100']['all']['set']-rows['scores'][key]['-100']['all']['fixed']))<1e-8
                costs[b,m]=dict(**c,**rows['test_cost'][key])
        arms[a]=dict(plans=frozen['plans'],table=rows,accounting=costs)
    return arms
class Snapshot(RoutingDoc):
    def start(self,topic,title,subtitle):
        if self.n:self.c.showPage()
        self.n+=1
        self.rect(0,0,W,4,teal)
        self.tx(L,32,'SKILL-S     /     '+topic.upper(),10.6,True,teal)
        self.tx(R,32,'TSP    +    CVRP       /       H20',10.5,True,muted,'right')
        self.tx(L,70,title,23,True,w=span)
        self.tx(L,97,subtitle,13.2,False,muted,w=span)
        self.rule(589)
        self.tx(L,607,'Interim results   /   Training in progress     •     TSP and CVRP     •     80 primary maps and 80 separate early maps',9.9,False,muted)
        self.tx(R,607,f'{self.n:02d}',10.5,True,teal,'right')
        self.c.bookmarkPage('s'+str(self.n));self.c.addOutlineEntry(topic,'s'+str(self.n))
def page(q,k,arms,b):
    equal=b=='equal'
    topic=f'Seed {k}    /    '+('189 opportunities'if equal else 'Matched training tokens')
    title=f'Seed {k}    /    '+('每边都用 189 次机会' if equal else '按训练 tokens 对齐')
    subtitle='两个起点各训练一遍，最后每边各交三条 skill。在同一批 40 张 TSP 和 40 张 CVRP 地图上重新写程序，三次搜索取平均。'
    if not equal:subtitle='先保存 189 次的结果，花费较低的一方可以继续训练。只按花费选最接近的 checkpoint。最终仍在同样的 80 张地图上测试。'
    q.start(topic,title,subtitle)
    rows=[];cost=[];gaps=[];failed=[]
    for a in starts:
        for m in methods:
            stats=scores(arms,b,a,m)
            s=stats['-100'];v=s['all']
            rows.append([a.capitalize(),names[m],*[f(s[t]['set'],3)for t in families],*[f(v[t],3)for t in ['fixed','set','gain','held_gain','blind']]])
            c=arms[a]['accounting'][b,m]
            cost.append([a.capitalize(),names[m],f"{c['actual']} / {c['opportunities']}",f"{c['tokens']:,}",f"{c['test_tokens']:,}",
                         f"{v['failures']} / 720",f(stats['0']['all']['set'],3)])
        s,o=[scores(arms,b,a,m)['-100']['all']for m in methods]
        t,u=[arms[a]['accounting'][b,m]['tokens']for m in methods]
        gaps.append(a.capitalize()+'    Skill-S 的 Set score 比 SkillOpt '+word(s['set']-o['set'])+'，Gain '+word(s['gain']-o['gain'])+
            '。两边的训练 tokens 分别为 '+mag(t)+' 和 '+mag(u)+'。')
    q.tbl(117,['Start','Method','TSP','CVRP','Fixed','Set','Gain','Held Gain','Blind'],rows,
          [97,104,86,86,80,80,80,103,78],rh=24.4,sz=11.8,hs=11.3,left=2)
    q.note(253,gaps,62,12.1)
    q.sub(339,'评估次数和 token 消耗')
    q.tbl(350,['Start','Method','实际 / 机会','Train tokens','Test tokens','失败次数','失败计 0 的 Set'],cost,
          [105,107,118,125,120,101,118],rh=22.8,sz=11.6,hs=11.2,left=2)
    q.lines(490,[
        'Fixed 为每个问题固定用一条时的分数。Set 允许事后每张图选一条，Gain 为两者之差。Held Gain 用两次实现选，用第三次打分。',
        'Blind 在看 test 成绩之前，用每个问题 12 张 selection 地图选定一条。主结果中失败给 −100 分。表末列只把失败改计 0 分。',
        ('Seed 1 仅用于观察两边花费，没有追加训练。相同起点的三次搜索共用，训练花费分别计给两边。' if k==1 else
         '同一份 checkpoint 可能同时用于两种预算比较。两页的训练花费不能相加，结果也不能算作两次独立的胜利。'),
        '这是单个 seed 的阶段结果。不同 seed 的表现可能不同。正式测试和早期 36 次检查用的是两批不同的地图。'],11.85,21)
def main(n):
    assert n in [1,2]
    assert not (DATA/'contrasts.csv').exists()
    q=Snapshot()
    for k in range(1,n+1):
        arms=load_pair(k)
        page(q,k,arms,'equal')
        if k>1:page(q,k,arms,'tokens')
    plan(q);selection(q)
    z=read_preview()
    preview_main(q,z,False);check_page(q,z)
    q.finalize(DEST)
if __name__=='__main__':main(int(sys.argv[1]))

