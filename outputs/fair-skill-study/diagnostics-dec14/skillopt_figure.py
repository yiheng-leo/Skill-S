"""Scientific line plots of all 27 matched SkillOpt histories. No smoothing or jitter."""
from pathlib import Path
from io import BytesIO
from statistics import fmean
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from skillopt_series import D,collect,average
from pypdf import PdfReader
import math
H,W=781,1134
O=D.parents[2]/'output'
P=O/'pdf'/'SkillOpt-training-curves.pdf'
F=O/'figures'
P.parent.mkdir(parents=True,exist_ok=True);F.mkdir(parents=True,exist_ok=True)
for face,file in [('b','Arial Bold'),('r','Arial')]:
    pm.registerFont(TTFont(face,'/System/Library/Fonts/Supplemental/'+file+'.ttf'))
buf=BytesIO(); c=Canvas(buf,pagesize=(W,H),invariant=1,pageCompression=1)
c.setTitle('SkillOpt training curves | Proposed and retained skills')
ink='#102f40';slate='#496370';pale='#e2eaec';green='#007765';orange='#b44a17';fog='#bed0d6';bg='#f0f5f6'
n=0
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
    text(1090,44,'SKILLOPT   /   TRAINING',12,'b',green,'r')
    text(44,76,sub,15,'r',slate)
def end(note):
    line(44,723,1090,723)
    text(44,747,note,13,'r',slate)
    text(1090,747,f'{n}   /   7',12,'b',slate,'r')
def seq(x,y,w,h,lo,hi,q,col,sw,opacity=1,dots=0):
    assert len(q)==12 and min(q)>=lo-1e-8 and max(q)<=hi+1e-8,(lo,hi,q)
    pts=[(x+w*i/11,y+h*(hi-v)/(hi-lo))for i,v in enumerate(q)]
    for l,r in zip(pts,pts[1:]):line(*l,*r,col,sw,opacity)
    if dots:
        for a,b in pts:circle(a,b,dots,col)
def axes(x,y,w,h,lo,hi,j,small=False):
    for i in range(j+1):
        v=lo+i*(hi-lo)/j
        label=f'{v:.2f}'if hi-lo<1 else f'{v:.1f}'if abs(v-round(v))>1.e-6 else f'{v:.0f}'
        yy=y+h*(j-i)/j
        line(x,yy,x+w,yy,'#9eb4bc' if abs(v)<1.e-6 else pale,1.05 if abs(v)<1.e-6 else .8)
        text(x-11,yy+4,label.replace('-','−'),10.5 if small else 13,'r',slate,'r')
    for i in range(12):
        xx=x+i*w/11
        text(xx,y+h+(16 if small else 21),str(i+1),10 if small else 13,'r',slate,'c')
def fmt(x):return f'{x:.3f}'.replace('-','−')
def plot(group,field,x,y,bounds,allruns):
    lo,hi,j=bounds
    m=average(group,field)
    color=orange if field=='proposed'else green
    text(x,y,'Proposed skill' if field=='proposed' else 'Skill kept after selection',17,'b',color)
    text(x+480,y,fmt(m[0])+'   →   '+fmt(m[-1]),16,'b',ink,'r')
    x+=43;y+=23;w=432;h=171
    axes(x,y,w,h,lo,hi,j)
    if allruns:
        for r in group:seq(x,y,w,h,lo,hi,r[field],color,1.25,.34)
    seq(x,y,w,h,lo,hi,m,color,2.9,1,3.55)
    if not allruns:
        for i in (0,11):
            a=x+w*i/11
            b=y+h*(hi-m[i])/(hi-lo)
            circle(a,b,5.0,color)
simple,detail=collect()
for overlay in (False,True):
    if not overlay:
        head('How SkillOpt scores changed with each update','Average score on 36 selection cases. Each panel has its own vertical scale so small changes remain visible. Higher is better.')
    else:
        head('All 27 SkillOpt training runs','Thin lines show individual runs. The bold line with dots shows their mean. Identical scores overlap. Each panel includes its full range.')
    for i,(group,name,info) in enumerate([(simple,'Simple starter','3 seeds × 3 chains'),(detail,'Detailed starters A, B and C','6 seeds × 3 chains')]):
        x=44+i*540
        rect(x,101,506,45,bg)
        text(x+14,130,name,18,'b')
        text(x+490,129,info,13,'r',slate,'r')
        limits=([(-90,10,5),(-6,9,5)] if i==0 else [(-30,10,4),(6,10,4)]) if overlay else ([(-25,0,5),(-2,3,5)] if i==0 else [(3,8,5),(7.6,8.2,6)])
        for k,field in enumerate(('proposed','kept')):
            plot(group,field,x+10,183+267*k,limits[k],overlay)
    text(W/2,699,'Skill evaluation number     ·     1 = starting skill     ·     2–12 = proposed updates',15,'b',ink,'c')
    end('A proposal can score lower. SkillOpt keeps the previous skill unless the proposal improves its score. Each failed case scores −100.')
def mini(x,y,row):
    u=row['proposed'];v=row['kept'];lo=min(u);hi=max(v)
    dx=max(.2,hi-lo)
    tick=next(k for k in [.05,.1,.2,.25,.5,1,2,2.5,5,10,15,20,25,30,40]if dx/k<=3.95)
    low=math.floor((lo-.02*dx)/tick)*tick;high=math.ceil((hi+.02*dx)/tick)*tick
    count=round((high-low)/tick)
    text(x,y,row['label'],14,'b')
    text(x+322,y,fmt(v[0])+'   →   '+fmt(v[-1]),12.5,'b',green,'r')
    x+=40;y+=19;w=277;h=114
    axes(x,y,w,h,low,high,count,True)
    seq(x,y,w,h,low,high,u,orange,1.5,1,2.4)
    seq(x,y,w,h,low,high,v,green,2.2)
    for i,(_,_,_,_,bad)in enumerate(row['rows']):
        if bad:
            xx=x+i*w/11;yy=y+h*(high-u[i])/(high-low)
            line(xx-3,yy-3,xx+3,yy+3,orange,1.5);line(xx-3,yy+3,xx+3,yy-3,orange,1.5)
for rows,title in [(simple,'Simple starter    /    All nine chains'),(detail[:9],'Detailed starters    /    Seeds 701–703'),(detail[9:],'Detailed starters    /    Seeds 801–803')]:
    head(title,'Each chart shows one chain. The two numbers show its starting and final kept scores. Vertical scales vary by chain.')
    for x,col,nm in [(45,orange,'Proposed score'),(238,green,'Kept score')]:
        line(x,103,x+25,103,col,2.6)
        if col==orange:circle(x+12.5,103,3.4,col)
        text(x+35,107,nm,13,'b',col)
    text(404,107,'×   At least one case failed',13,'b',orange)
    text(1086,107,'Seed · chain     /     12 evaluations per chain',13,'r',slate,'r')
    for i,r in enumerate(rows):mini(44+(i%3)*362,142+(i//3)*193,r)
    text(W/2,702,'Skill evaluation number',14,'b',ink,'c')
    end('Each point is a mean across 12 TSP, 12 CVRP and 12 bin packing cases. Scores come from training. No test cases enter these curves.')
import statistics as st
def spread(field):
    kept=field=='kept'
    head('How consistently did the kept skill improve?' if kept else 'How much did individual proposals vary?',
         'Change in selection score from each run’s own starting point. All runs begin at zero. The vertical scale differs across panels.')
    col=green if kept else orange
    fill='#abdfd1' if kept else '#f5c6aa'
    rect(45,97,32,13,fill);text(86,109,'Middle 50% of runs',14,'b')
    line(282,103,315,103,col,3);circle(299,103,3.6,col);text(325,109,'Median',14,'b')
    for i in range(3):line(443+i*13,103,449+i*13,103,ink,2.0)
    text(486,109,'Average',14,'b')
    line(615,103,653,103,col,1.2,.4);text(665,109,'Individual runs',14,'b')
    text(1088,109,'Higher is better',13,'r',slate,'r')
    groups=[simple,detail[::3],detail[1::3],detail[2::3]]
    ranges=[(0,10,5),(0,.25,5),(0,2.5,5),(0,.25,5)] if kept else [(-90,10,5),(-40,10,5),(-40,10,5),(-40,10,5)]
    for i,rows in enumerate(groups):
        a=50+i%2*536;b=153+(i//2)*273
        data=[[j-r['kept'][0]for j in r[field]]for r in rows]
        med=[st.median(r)for r in zip(*data)]
        avg=[fmean(r)for r in zip(*data)]
        q1,_,q3=list(zip(*(st.quantiles(v,n=4,method='inclusive')for v in zip(*data))))
        title=['Simple starter','Detailed A','Detailed B','Detailed C'][i]
        text(a,b,title,17,'b')
        better=sum(r[-1]>1.e-9 for r in data)
        info=f'{better} / {len(rows)} improved' if kept else f'{len(rows)} chains'
        text(a+488,b,info,14,'b',slate,'r')
        x=a+42;y=b+18;w=434;h=165
        lo,hi,ticks=ranges[i]
        xx=lambda j:x+w*j/11
        yy=lambda v:y+h*(hi-v)/(hi-lo)
        axes(x,y,w,h,lo,hi,ticks)
        path=c.beginPath();path.moveTo(xx(0),H-yy(q1[0]))
        for j in range(1,12):path.lineTo(xx(j),H-yy(q1[j]))
        for j in range(11,-1,-1):path.lineTo(xx(j),H-yy(q3[j]))
        path.close()
        c.saveState();c.setFillColor(HexColor(fill));c.setFillAlpha(.74);c.drawPath(path,fill=1,stroke=0);c.restoreState()
        for v in data:seq(x,y,w,h,lo,hi,v,col,1.25,.32)
        seq(x,y,w,h,lo,hi,med,col,2.8,1,3.3)
        c.saveState();c.setDash(5,4);seq(x,y,w,h,lo,hi,avg,ink,1.9);c.restoreState()
        f=lambda v:f'{v:+.2f}'.replace('-','−') if abs(v)>.00005 else '0.00'
        text(a+41,b+230,'Final median   '+f(med[-1]),13.5,'b',ink)
        text(a+476,b+230,'Middle 50%     '+f(q1[-1])+' to '+f(q3[-1]),13,'r',slate,'r')
    text(W/2,700,'Skill evaluation number     ·     1 = starting skill',15,'b',ink,'c')
    end('The band spans the 25th to 75th percentiles at each step. Some curves coincide. Each score covers 36 selection cases.')
spread('kept');spread('proposed')
c.showPage();c.save()
assert n==7 and len(PdfReader(BytesIO(buf.getvalue())).pages)==n
P.write_bytes(buf.getvalue())
print(P)

