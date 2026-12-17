"""Plot observed heuristic drafts, keeping each skill text and each problem fixed."""
from pathlib import Path
from io import BytesIO
from statistics import fmean
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
import json,statistics as st
D=Path(__file__).resolve().parent
from pypdf import PdfReader
import math
H,W=781,1134
O=D.parents[2]/'output'
P=O/'pdf'/'Skill-S-inner-search.pdf'
F=O/'figures'
P.parent.mkdir(parents=True,exist_ok=True);F.mkdir(parents=True,exist_ok=True)
for face,file in [('b','Arial Bold'),('r','Arial')]:
    pm.registerFont(TTFont(face,'/System/Library/Fonts/Supplemental/'+file+'.ttf'))
buf=BytesIO(); c=Canvas(buf,pagesize=(W,H),invariant=1,pageCompression=1)
c.setTitle('Skill-S | Inner search, H1 to H20')
ink='#102f40';slate='#496370';pale='#e2eaec';green='#007765';orange='#b44a17';fog='#bed0d6';bg='#f0f5f6'
n=0
have_trained=(D/'trained20/result.json').is_file()
def text(x,y,s,size=14,face='r',col=ink,al='l'):
    s=str(s); k={'c':.5,'r':1,'l':0}[al]
    w=pm.stringWidth(s,face,size)
    assert x-k*w>1 and x+(1-k)*w<W and 1<y<H
    c.setFillColor(HexColor(col));c.setFont(face,size);c.drawString(x-k*w,H-y,s)
def line(x,y,x1,y1,col=pale,w=1,opacity=1):
    c.saveState();c.setStrokeColor(HexColor(col));c.setStrokeAlpha(opacity);c.setLineWidth(w);c.setLineCap(1);c.line(x,H-y,x1,H-y1);c.restoreState()
def rect(x,y,w,h,col):c.setFillColor(HexColor(col));c.rect(x,H-y-h,w,h,fill=1,stroke=0)
def circle(x,y,r,col):c.setFillColor(HexColor(col));c.circle(x,H-y,r,fill=1,stroke=0)
def head(title,sub):
    global n
    if n:c.showPage()
    n+=1
    text(44,47,title,27,'b')
    text(1090,44,'SKILL-S    /    INNER SEARCH',12,'b',green,'r')
    text(44,76,sub,15,'r',slate)
def end(note):
    line(44,723,1090,723)
    text(44,747,note,13,'r',slate)
    text(1090,747,f'{n}   /   {11 if have_trained else 8}',12,'b',slate,'r')
plan=json.loads((D/'inner-design.json').read_text())
seeds=plan['blocks']
families=['tsp','cvrp','bp']
labels=['simple','minimal','A-strict','B-strict','A-flex','B-flex']
titles=['Simple','Minimal','Detailed A  ·  strict','Detailed B  ·  strict','Detailed A  ·  flexible','Detailed B  ·  flexible']
desc=['Choose a low-cost action. If two are close, keep more options open.',
      'Find any feasible rule that improves the objective. The agent decides how.',
      'Compare the full cost of greedy completions. Follow the pseudocode closely.',
      'Give the first step extra weight. Follow the pseudocode closely.',
      'Compare the full cost of greedy completions. The agent can change specific decisions.',
      'Give the first step extra weight. The agent can change specific decisions.']
names={'tsp':'TSP','cvrp':'CVRP','bp':'Bin packing'}
rows={}
for a in labels:
    for f in families:
        for b in seeds:
            z=json.loads((D/'pilot'/str(b)/a/(f+'.json')).read_text())
            assert len(z)==20
            for i,t in enumerate(z):
                assert len(t['design'])==28
                assert t['kept']==1+max(range(i+1),key=lambda j:(-z[j]['design'].count(-100),st.mean(z[j]['design'])))
            rows[a,f,b]=z
def raw(z):return [fmean(r['design']) for r in z]
def kept(z):return [fmean(z[r['kept']-1]['design']) for r in z]
def clean(z):return [None if -100 in r['design'] else fmean(r['design']) for r in z]
def avg(ls):return [fmean(q) if (q:=[v for v in vs if v is not None]) else None for vs in zip(*ls)]
def fmt(v):
    if v is None:return '—'
    return f'{v:.2f}'.replace('-','−') if abs(v)>.00499 else '0.00'
def coord(x,y,w,h,lo,hi):
    return lambda i,v:(x+w*i/19,y+h*(hi-v)/(hi-lo))
def axes(x,y,w,h,lo,hi,j,wide=False):
    tr=coord(x,y,w,h,lo,hi)
    for i in range(j+1):
        v=lo+(hi-lo)*i/j
        xx,yy=tr(0,v)
        line(x,yy,x+w,yy,'#a4b8c0' if abs(v)<1.e-6 else pale,1.05 if abs(v)<1.e-6 else .75)
        tx=str(int(round(v))) if abs(v-round(v))<1.e-6 else f'{v:.2f}'.rstrip('0')
        text(x-10,yy+4,tx.replace('-','−'),11.5,'r',slate,'r')
    for i in range(20):
        xx,_=tr(i,0)
        if i in [1,4,9,14,19]:line(xx,y,xx,y+h,'#d6e0e3',.65)
        if i in (0,1,4,9,14,19) or wide:text(xx,y+h+17,str(i+1),11.5,'b' if i in (1,19) else 'r',ink if i in (1,19) else slate,'c')
        else:line(xx,y+h,xx,y+h+3,fog,.7)
    return tr
def series(pt,q,col,sw=2.3,mark=2.7,style='dot',opacity=1):
    c.saveState()
    c.setLineJoin(1);c.setLineCap(1);c.setLineWidth(sw);c.setStrokeColor(HexColor(col));c.setStrokeAlpha(opacity);c.setFillAlpha(opacity)
    if style=='dash':c.setDash([6,4])
    path=c.beginPath();was=False
    for i,v in enumerate(q):
        if v is None:was=False;continue
        x,y=pt(i,v)
        if was:path.lineTo(x,H-y)
        else:path.moveTo(x,H-y)
        was=True
    c.drawPath(path,stroke=1,fill=0)
    if mark:
        for i,v in enumerate(q):
            if v is not None:
                x,y=pt(i,v)
                if style=='dash':rect(x-mark,y-mark,2*mark,2*mark,col)
                else:circle(x,y,mark,col)
    c.restoreState()
def key(x,y,txt,col,dashed=False):
    if dashed:
        for j in range(3):line(x+13*j,y-4,x+13*j+8,y-4,col,2.7)
        rect(x+14,y-7,6,6,col)
    else:
        line(x,y-4,x+34,y-4,col,2.7)
        circle(x+17,y-4,3.2,col)
    text(x+43,y,txt,14,'b',col)
def bounds(q):
    v=[t for ys in q for t in ys if t is not None]
    low,high=min(v),max(v)
    if high-low<.01:
        return (math.floor(low)-1,math.floor(low)+1,2)
    step=next(t for t in [.05,.1,.2,.25,.5,1,2,2.5,5,10,15,20,25,30,40,50,100]if (high-low)/t<=4.1)
    ll=math.floor(low/step)*step;hh=math.ceil(high/step)*step
    return ll,hh,int(round((hh-ll)/step))
def tally(q,fn):
    delta=[fn(z)[-1]-fn(z)[1]for z in q if fn(z)[-1] is not None and fn(z)[1] is not None]
    return [sum(t>1e-8 for t in delta),sum(abs(t)<=1e-8 for t in delta),sum(t< -1e-8 for t in delta)]
head('How the heuristic changes from H1 to H20','Each panel holds one skill fixed. Each point averages 5 runs for each of TSP, CVRP and bin packing, with 28 design cases per problem.')
key(44,110,'New draft at this step',orange)
key(284,110,'Best kept so far',green,True)
text(1090,110,'Score vs. reference   /   Higher is better   /   0 = reference',14,'r',slate,'r')
for j,(a,title) in enumerate(zip(labels,titles)):
    zs=[rows[a,f,b]for f in families for b in seeds]
    r,k=[avg([fn(z)for z in zs])for fn in (raw,kept)]
    print(a,'new',fmt(r[1]),fmt(r[-1]),'kept',fmt(k[1]),fmt(k[-1]),'W/T/L',tally(zs,raw),tally(zs,clean))
    x=44+540*(j%2);y=150+188*(j//2)
    text(x,y,title,17,'b')
    text(x+496,y,'H2   '+fmt(r[1])+'     →     H20   '+fmt(r[-1]),14,'b',orange,'r')
    lo,hi,div=((-40,5,3)if j<2 else(-10,10,4))
    assert min(r+k)>=lo and max(r+k)<=hi
    pt=axes(x+40,y+18,456,115,lo,hi,div)
    series(pt,k,green,2.6,2.65,'dash')
    series(pt,r,orange,2.2,2.9)
text(567,702,'Heuristic draft number   /   H1 is the first attempt. Each revision sees the previous draft and its scores.',14,'b',ink,'c')
end('Failed cases score −100. Both lines use the same design cases. The top row uses a wider score range. Pages 2–7 show each run.')
def band(pt,ls):
    if any(None in q for q in ls):return
    low=[];high=[]
    for i,z in enumerate(zip(*ls)):
        q=sorted(z)
        low.append(pt(i,q[1]));high.append(pt(i,q[3]))
    p=c.beginPath()
    for t,(x,y)in enumerate(low+high[::-1]):
        if t:p.lineTo(x,H-y)
        else:p.moveTo(x,H-y)
    p.close();c.saveState();c.setFillColor(HexColor('#dce7f0'));c.setFillAlpha(.77);c.drawPath(p,stroke=0,fill=1);c.restoreState()
for j,(a,title) in enumerate(zip(labels,titles)):
    head(title+'   /   Every new heuristic',desc[j])
    text(44,111,'All five runs, including errors',17,'b')
    text(584,111,'Only drafts that passed all 28 cases',17,'b')
    text(44,135,'Blue band = middle 50% of scores across runs.',13,'r',slate)
    text(584,135,'A gap marks an excluded draft. The number of runs can change.',13,'r',slate)
    for m,f in enumerate(families):
        zs=[rows[a,f,b]for b in seeds]
        for col,fn in enumerate([raw,clean]):
            ls=[fn(z)for z in zs];r=avg(ls)
            x=44+540*col;y=171+171*m
            text(x,y,names[f],16,'b')
            text(x+496,y,'H2   '+fmt(r[1])+'     →     H20   '+fmt(r[-1]),13.5,'b',orange,'r')
            lim=bounds(ls)
            pt=axes(x+40,y+17,456,101,*lim)
            if col==0:band(pt,ls)
            for q in ls:series(pt,q,'#567795',1.05,1.35,opacity=.72)
            series(pt,r,orange,2.2,2.4)
    key(44,695,'Mean score',orange)
    key(230,695,'One run', '#567795')
    text(1090,695,'X = draft number     /     Y = score vs. reference     /     Each panel has its own scale',13,'r',slate,'r')
    end('The same five seeds (91401–91405) are used for each problem. Overlapping lines indicate matching scores. No smoothing.')
def example():
    ex=json.loads((D/'inner-map.json').read_text())
    change=json.loads((D/'inner-drift.json').read_text())
    z=rows['A-strict','tsp',91403]
    m=raw(z)
    assert all(abs(i-m[0])<1.e-8 for i in m[:16])
    assert all(abs(i-m[-1])<1.e-8 for i in m[16:])
    head('One change at H17 made the route longer','TSP   /   Detailed A   /   Seed 91403   /   All 20 drafts successfully solved all 28 design maps.')
    key(44,117,'New heuristic',orange)
    key(247,117,'Heuristic kept',green,True)
    text(1090,117,'Mean score on 28 maps   /   Higher is better',14,'b',slate,'r')
    pt=axes(85,145,981,109,0,12,3,True)
    series(pt,kept(z),green,3.6,3.7,'dash')
    series(pt,m,orange,1.98,2.32)
    text(103,158,'H1–H16     '+fmt(m[0]),13,'b',orange)
    text(1068,218,'H17–H20     '+fmt(m[-1]),13,'b',orange,'r')
    text(44,312,'First design map   /   Start and finish at the square. The arrow shows the first move.',15.5,'b')
    text(1090,312,'Shorter route = better',14,'r',slate,'r')
    for j,(k,col)in enumerate([('h16',green),('h20',orange)]):
        x=44+535*j
        points=[(x+22+257*a,368+257*(1-b))for a,b in ex['coords']]
        trip=ex[k]['path']
        length=sum(math.dist(ex['coords'][a],ex['coords'][b])for a,b in zip(trip,trip[1:]))
        assert abs(length-ex[k]['length'])<1.e-7
        assert abs(100*(ex['reference']/length-1)-z[int(k[1:])-1]['design'][0])<1.e-7
        text(x,348,('H16    Nearest city in simulation','H20    One extra step in simulation')[j],17,'b',col)
        for i,(a,b)in enumerate(zip(trip,trip[1:])):
            line(*points[a],*points[b],col,3.15 if not i else 1.85)
        for a,b in points:circle(a,b,4.5,'#ffffff');circle(a,b,3.5,col)
        a,b=points[0];rect(a-5,b-5,10,10,ink)
        p,q=points[trip[1]];theta=math.atan2(q-b,p-a)
        cx,cy=a+.61*(p-a),b+.61*(q-b)
        for da in (-.49,.49):line(cx,cy,cx-10*math.cos(theta+da),cy-10*math.sin(theta+da),col,2.5)
        sx=x+309
        text(sx,407,'Route length',14,'r',slate)
        text(sx,441,f'{length:.3f}',27,'b',col)
        text(sx,480,'Score on this map',14,'r',slate)
        text(sx,513,fmt(ex[k]['score']),24,'b',col)
        text(sx,565,'First move',14,'r',slate)
        text(sx,592,'Start  →  City '+str(trip[1]),16,'b',ink)
    line(563,358,563,617)
    text(44,656,'What happens if we undo just that change?',16,'b',green)
    a=change['rows']['design']['h20_to_reverted'];b=change['rows']['selection']['h20_to_reverted']
    text(44,682,f'With the extra term set to zero, H20 matched H16 on all 28 maps. The mean score went from {fmt(a["mean_a"])} to {fmt(a["mean_b"])}.',14)
    text(44,705,f'On 12 separate maps, the same change helped on {b["win"]} and hurt on {b["loss"]}. The mean went from {fmt(b["mean_a"])} to {fmt(b["mean_b"])}.',14)
    end('This example was chosen after inspecting the logs. It explains one failure mode. No edited program was used for training or selection.')
example()
def trained_pages():
    from trained_summary import data,seq as series_mean,compare
    t=data()
    seeds=sorted({k[0]for k in t})
    seed_groups=[{k:z for k,z in t.items() if k[0]==s}for s in seeds]
    head('H1 to H20 with the skills Skill-S learned','Three training seeds started from the simple skill. For each final skill we ran 3 searches per problem. All 81 searches lasted 20 drafts.')
    key(44,110,'New draft',orange)
    key(203,110,'Best kept on design cases',green,True)
    key(476,110,'New drafts for one training seed', '#6d879e')
    text(1090,110,'Higher is better   /   0 = reference',13.5,'r',slate,'r')
    for j,(nm,k)in enumerate([('Design score   ·   28 cases per problem','design'),('Fresh score   ·   40 separate cases per problem','fresh')]):
        x,y=101,149+266*j
        r=series_mean(t,k);a=series_mean(t,k+'_kept')
        q=[series_mean(g,k) for g in seed_groups]
        text(44,y,nm,17,'b')
        text(1090,y,'New drafts     H2   '+fmt(r[1])+'      H10   '+fmt(r[9])+'      H20   '+fmt(r[-1]),14,'b',orange,'r')
        lo,hi,d=bounds(q+[r,a])
        pt=axes(x,y+24,968,154,lo,hi,d,True)
        for v in q:series(pt,v,'#6d879e',1.15,1.65,opacity=.75)
        series(pt,a,green,2.65,3.05,'dash')
        series(pt,r,orange,2.8,3.25)
        w,eq,l=compare(t,k)[-3:]
        text(x,y+222,f'H20 vs. H2 for the new draft     {w} better    /    {eq} tied    /    {l} worse',13.5,'b',ink)
        text(1069,y+222,'Kept     H2   '+fmt(a[1])+'      H10   '+fmt(a[9])+'      H20   '+fmt(a[-1]),13.5,'b',green,'r')
    text(567,695,'Draft number   /   Every skill stays fixed. The agent revises its last draft using design scores only.',14,'b',ink,'c')
    end('Each line averages individual heuristic scores. No best skill is chosen per case. Failures score −100. H11–H20 extend the earlier runs.')
    head('Where do revisions help?','Each row contains 27 searches after training. The right column uses the same programs as the left, scored on separate cases.')
    key(44,108,'New draft',orange)
    key(205,108,'Best kept on design cases',green,True)
    text(1090,108,'New draft means shown for H2 and H20',14,'r',slate,'r')
    for m,f in enumerate(families):
        rows1={u:z for u,z in t.items()if u[2]==f}
        qs=[series_mean(rows1,k) for k in ['design','design_kept','fresh','fresh_kept']]
        lim=bounds(qs)
        for col,nm in enumerate(['Design','Fresh']):
            x=44+540*col;y=151+181*m
            r,a=qs[2*col:2*col+2]
            text(x,y,names[f]+'   /   '+nm,16,'b')
            text(x+496,y,'H2   '+fmt(r[1])+'     →     H20   '+fmt(r[-1]),13.5,'b',orange,'r')
            pt=axes(x+40,y+17,456,112,*lim)
            series(pt,a,green,2.4,2.6,'dash')
            series(pt,r,orange,2.15,2.9)
    text(567,696,'X = draft number   /   Y = score vs. reference   /   Both charts in a row share the same scale.',14,'b',ink,'c')
    end('A draft can win on the 28 design cases and lose on the 40 fresh cases. The agent never sees scores on the fresh cases.')
    head('All 81 searches after training','Each thin line follows one new draft at a time for one skill. Each panel has three final skills and three restarts per skill.')
    key(44,110,'Mean of nine searches',orange)
    key(300,110,'One search', '#567795')
    text(1090,110,'Scores on 28 design cases per problem',14,'r',slate,'r')
    for k,s in enumerate(seeds):
        for m,f in enumerate(families):
            xs=[[q['design']for q in z]for u,z in t.items()if u[0]==s and u[2]==f]
            assert len(xs)==9
            x=44+355*k;y=156+177*m
            text(x,y,names[f],15,'b')
            text(x+320,y,'Seed '+s,13.5,'b',slate,'r')
            pt=axes(x+40,y+18,282,113,*bounds(xs))
            for v in xs:series(pt,v,'#567795',1.05,1.05,opacity=.64)
            series(pt,avg(xs),orange,2.2,2.2)
    text(567,694,'X = draft number   /   Y = score vs. reference   /   Each panel has its own scale.',14,'b',ink,'c')
    end('Each column is a separate training seed. These 81 searches share nine final skill slots and come from three training runs.')
if have_trained:
    trained_pages()
c.showPage();c.save()
blob=buf.getvalue()
assert len(PdfReader(BytesIO(blob)).pages)==(11 if have_trained else 8)
assert len(rows)==90 and sum(map(len,rows.values()))==1800
print('all W/T/L',tally(list(rows.values()),raw),tally(list(rows.values()),clean))
P.write_bytes(blob)
print(P,len(blob))
