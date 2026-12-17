"""Reader example, visualizing only already-scored decisions."""
import json,statistics as stat
from report_tools import *

def sketch(q,item,skill,x,y,won):
    width=177
    slot=item['members'][skill]
    first=slot[0]
    paths=first['routes']
    pts=item['geometry']['coordinates']
    assert len(pts)==17
    q.rect(x,y,width,166,mint if won else pale)
    q.tx(x+width*.5,y+16.8,skill+'     '+f(first['total'],3),12.6,True,teal if won else ink,'center')
    def xy(idx):
        a,b=pts[idx]
        return x+width*.5+(a-.5)*123,H-y-91+(b-.5)*123
    palette=['#1578B1','#B5491B','#67468A','#008370','#A66500','#536378','#AA3669']
    q.c.saveState()
    q.c.setLineCap(1)
    for n,path in enumerate(paths):
        q.c.setStrokeColor(HexColor(palette[n]))
        q.c.setLineWidth(1.18)
        for i,j in zip(path,path[1:]):
            q.c.line(*xy(i),*xy(j))
    for n in range(1,len(pts)):
        q.c.setFillColor(HexColor(ink));q.c.setStrokeColor(HexColor(wh))
        q.c.setLineWidth(.68)
        q.c.circle(*xy(n),2.42,stroke=1,fill=1)
    a,b=xy(0)
    q.c.setFillColor(HexColor(ink))
    q.c.rect(a-3.85,b-3.85,7.7,7.7,fill=1,stroke=1)
    q.c.restoreState()
def crossings(q):
    record=json.loads((HERE/'tables'/'route_example.json').read_text())
    stats=list(csv.DictReader((HERE.parent/'followup-dec16'/'tables'/'pattern_abc_overview.csv').open()))
    u={r['method']:r for r in stats if r['budget']=='36'}
    assert all(int(u[k]['blocks'])==18 for k in ('set','same','start','opt'))
    assert [int(u[k]['strong_both'])for k in ('set','opt','start','same')]==[2,0,0,0]
    q.start('C    /    A pair of CVRP maps','同样是 16 位客户，容量都是 18，赢家却换了',
           'Skill-S，seed 91503，36 次预算。两张地图都属于 tight capacity。图中是第 1 次搜索留下的路线和总距离，越短越好。')
    cards=record['cases']
    for x,k,w in [(L,'10','s18'),(L+412,'26','s12')]:
        item=cards[k]
        q.tx(x,132,'CVRP   '+k,13.2,True,ink)
        q.tx(x+378,132,w+'  路线最短',12.8,True,teal,'right')
        for z,which in enumerate(('s12','s18')):
            sketch(q,item,which,x+z*201,145,which==w)
    q.lines(333,['方块是 depot，圆点是客户，一种线色表示一趟车。两条 skill 都会预看下一步。s12 还明确计入绕路后回 depot 的成本变化。',
                 '下表给出三次独立搜索的分数范围，越高越好。包括图中没画的 s05。两张地图上，赢家的最低分都高于另外两条的最高分。'],12.25,18)
    def spread(item,which):
        val=[z['score']for z in item['members'][which]]
        if max(val)-min(val)<1e-8:return d(val[0])+'   (3 次相同)'
        return d(min(val))+'  到  '+d(max(val))
    rows=[['CVRP  '+k]+[spread(item,which)for which in record['ids']]for k,item in cards.items()]
    q.tbl(367,['同组里的地图','s05','s12','s18'],rows,[1.05,1.5,1.55,1.55],rh=24.1,sz=12,hs=11.7,marks={(0,3):teal,(1,2):teal})
    q.note(457,['只看这次训练的 40 张 CVRP 地图，s12 和 s18 各有 7 张达到这个严格条件。其余 26 张没有这么明确的赢家。',
                '我们看过分数后挑选这两张图来解释现象。它们能说明同类地图也会换赢家，不能说明事前就能选对。'],59,12.7)
    def counts(m):
        return '、'.join(next(r['strong_both'] for r in stats if r['method']==m and int(r['budget'])==b)for b in (36,72,144))
    q.lines(538,['看全部 6 个 seeds × 3 个问题。每组至少要有两个位置在不同题上严格胜出，并要求该题上的九份代码都有效。',
                 f"按 36、72、144 次的顺序，Skill-S 在 18 组里分别有 {counts('set')} 组满足，SkillOpt 为 {counts('opt')} 组。",
                 '两组重复同一段文字的对照在三个预算下均为 0 组。这个判据来自事后分析，题目和 seeds 也有复用。'],11.95,16.8,muted)
