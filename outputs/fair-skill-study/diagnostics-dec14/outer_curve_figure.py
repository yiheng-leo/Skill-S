"""Regenerate a single diagnostic figure from frozen logs without calling any agent.
Run using the report environment. Every y value is a current score, with no
smoothing, higher envelope, imputation or added model samples.
"""
import io, json, shutil
from pathlib import Path
from statistics import fmean as mean
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
import pypdfium2 as pdfium

D=Path(__file__).resolve().parent
assert shutil.disk_usage(D).free > 40.25*2**30
def get(key):return json.loads((D/(key+'.json')).read_text())
seeds=[91501,91502,91503]
xcheck=get('train_curve')['runs']
def setscore(rows):
    assert len(rows)==3
    return mean(max(s) for s in zip(*[list(map(mean,zip(*r,strict=True))) for r in rows],strict=True))
def trajectory(start,seed,n):
    m={}; history={'design':[], 'selection':[]}
    for i in range(n+1):
        g=get(f'outer/runs/{seed}/{start}/set/g{i}')
        assert g['generation']==i and g['budget']==6*(i+1)
        for r in g['members']:
            m[r['id']]=[get(k)for k in r['cache_tags']]
            assert len(m[r['id']])==2 and all(q['skill']==r['skill']for q in m[r['id']])
        ids=g['ids']
        assert g['texts']==[m[k][0]['skill']for k in ids]
        for split in history:
            rows=[[q[split]for q in m[k]]for k in ids]
            assert all(len(v)=={'design':84,'selection':36}[split]for row in rows for v in row)
            s=setscore(rows)
            assert abs(s-xcheck[start][str(seed)]['rounds'][i]['all_three'][split])<1e-8
            history[split].append(s)
    return history
def fresh(seed,i):
    stem=f'{seed}-simple-{6*(i+1)}-3-set'
    assert get('outer/frozen/'+stem)==get(f'outer/runs/{seed}/simple/set/g{i}')['texts']
    records=get('outer/scores/'+stem)['rows']
    assert len(records)==9 and all(len(z['scores'])==120 for z in records)
    val=setscore([[r['scores']for r in records[j:j+3]] for j in (0,3,6)])
    assert abs(val-get('outer_summary')['cells'][stem.split('-',1)[1]][str(seed)]['set'])<1e-8
    return val
runs={a:[trajectory(a,s,n)for s in seeds]for a,n in [('simple',11),('minimal',5),('A-strict',5)]}
def series(start='simple',key='selection'):return list(map(mean,zip(*[x[key]for x in runs[start]],strict=True)))
sel=series();design=series(key='design')
green={i:mean(fresh(s,i)for s in seeds)for i in (5,11)}
assert [round(v,3)for v in [sel[0],sel[5],sel[11],*green.values()]]==[1.759,2.674,4.009,-.725,1.700]
W,H=1200,514
doc=io.BytesIO();c=Canvas(doc,pagesize=(W,H),invariant=1)
for font,name in [('r','Arial'),('b','Arial Bold')]:
    pdfmetrics.registerFont(TTFont(font,'/System/Library/Fonts/Supplemental/'+name+'.ttf'))
ink='#132f43';muted='#4c6372';rule='#d9e2e7'
blue='#1269a3';gold='#b25009';teal='#00775c';plum='#735192';neutral='#547387'
def txt(x,y,s,sz=13,col=ink,b=False,pos=0):
    f='b' if b else 'r'
    w=pdfmetrics.stringWidth(s,f,sz);x-=pos*w
    assert x>0 and x+w<W and 0<y<H,(s,x,x+w,y)
    c.setFillColor(HexColor(col));c.setFont(f,sz);c.drawString(x,H-y,s)
def line(x,y,X,Y,color=rule,lw=1):
    c.setStrokeColor(HexColor(color));c.setLineWidth(lw);c.line(x,H-y,X,H-Y)
def mark(x,y,color,shape,r=3.5):
    c.setFillColor(HexColor(color))
    if shape=='dot':c.circle(x,H-y,r,fill=1,stroke=0)
    elif shape=='square':c.rect(x-r,H-y-r,2*r,2*r,fill=1,stroke=0)
    elif shape=='triangle':
        p=c.beginPath();p.moveTo(x,H-y+r*1.22);p.lineTo(x-r,H-y-r*.82);p.lineTo(x+r,H-y-r*.82);p.close();c.drawPath(p,stroke=0,fill=1)
    elif shape=='diamond':
        p=c.beginPath();p.moveTo(x,H-y+r*1.2);p.lineTo(x-r,H-y);p.lineTo(x,H-y-1.2*r);p.lineTo(x+r,H-y);p.close();c.drawPath(p,stroke=0,fill=1)
def panel(left,n,lo,hi,ticks,xt,title,sub):
    txt(left,110,title,18,ink,True);txt(left,132,sub,13,muted)
    x=lambda g:left+27+g/n*277
    y=lambda s:161+194*(hi-s)/(hi-lo)
    for z in ticks:
        line(x(0),y(z),x(n),y(z),rule if z else '#9ab0bb')
        txt(x(0)-8,y(z)+4,str(z).replace('-','−'),12,muted,pos=1)
    for i in xt:txt(x(i),382,'G'+str(i),12,muted,pos=.5)
    return x,y
def draw(axes,vs,color,name,style='dot',offset=0,dash=(),width=2.35):
    x,y=axes;ps=sorted(vs.items()) if isinstance(vs,dict)else list(enumerate(vs))
    c.saveState()
    if dash:c.setDash(dash)
    if not isinstance(vs,dict):
        c.setLineJoin(1);p=c.beginPath();p.moveTo(x(0),H-y(ps[0][1]))
        for i,v in ps[1:]:p.lineTo(x(i),H-y(v))
        c.setLineWidth(width);c.setStrokeColor(HexColor(color));c.drawPath(p,stroke=1,fill=0)
    c.restoreState()
    for i,v in ps:mark(x(i),y(v),color,style,5.3 if style=='triangle' else 3.3)
    i,v=ps[-1]
    if abs(offset)>4:line(x(i)+4,y(v),x(i)+12,y(v)+offset,color,1)
    txt(x(i)+15,y(v)+4+offset,name,12.6,color,True)
txt(30,40,'Skill-S set score across outer generations',26,ink,True)
txt(30,67,'TSP, CVRP and online bin packing     /     Three training seeds     /     Higher scores are better',15,muted)
line(30,81,1170,81)
a=panel(30,11,-1.5,6,[-1,0,1,2,3,4,5,6],[0,2,5,8,11],'A   Simple start','Mean scores at each measured checkpoint')
draw(a,design,blue,'Design');draw(a,sel,gold,'Selection','square',3,(6,3))
draw(a,green,teal,'Fresh','triangle')
for i,v in green.items():txt(a[0](i),a[1](v)-11,f'{v:+.2f}',12.8,teal,True,.5)
b=panel(426,11,-1.5,6,[-1,0,1,2,3,4,5,6],[0,2,5,8,11],'B   Same start, different seeds','Simple start, selection scores')
for r,s,co,sh,of in zip(runs['simple'],seeds,[plum,neutral,'#9f555a'],['square','dot','diamond'],[0,11,1]):
    draw(b,r['selection'],co,str(s),sh,of,width=1.65)
draw(b,sel,ink,'Mean','dot',-6,width=3)
e=panel(799,5,-2.5,9,[-2,0,2,4,6,8],range(6),'C   Different starting skills','Mean selection score over the first five rounds')
for init,co,name,style,dash in [('A-strict',plum,'Detailed A','diamond',()),('simple',gold,'Simple','square',(6,3)),('minimal',neutral,'Minimal','dot',())]:
    draw(e,series(init)[:6],co,name,style,dash=dash)
line(30,404,1170,404)
txt(30,428,'G0 is the initial three-slot set. G5 and G11 correspond to 36 and 72 evaluation opportunities. All lines use the current set at each generation.',14,ink)
txt(30,454,'Design (84 cases) and selection (36 cases) both inform training. Fresh scores use newly generated code and 120 separate cases per seed.',14,muted)
txt(30,479,'Only G5 and G11 have fresh scores for Simple. Minimal and Detailed A ended at G5. No missing checkpoints were filled in.',14,muted)
c.showPage();c.save()
out=D.parents[2]/'output/figures/Skill-S-outer-curves.png'
with pdfium.PdfDocument(doc.getvalue()) as d:
    im=d[0].render(scale=2).to_pil()
    im.save(out)
print(out,im.size,'verified 72 checkpoint snapshots; 6 independent readout records')

