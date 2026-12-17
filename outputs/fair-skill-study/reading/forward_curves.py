"""Raw retained-set trajectories. Avoid best-so-far smoothing or test leakage."""
from training_paths import read,native,trend,HERE,ROOT
from guide_pdf import canvas
from reportlab.lib.colors import HexColor
from statistics import fmean
import math,json
OUT=ROOT/'forward-study'
SEEDS=(501,502,503,601,602,603)
def series():
    d=read(OUT/'edit-audit.json')['seeds']
    curves={'set':{},'native':{}}
    for seed in SEEDS:
        curves['set'][str(seed)]=d[str(seed)]['rounds']
        curves['native'][str(seed)]=native(OUT/f'seed-{seed}',seed)[0]
    summary={}
    for k,by in curves.items():
        lines=list(by.values())
        a=[dict(slot=t[0]['slot'],selection=fmean(row['selection'] for row in t)) for t in zip(*lines)]
        summary[k]=dict(mean=a,trend=trend(a,'selection'),runs=by)
    (OUT/'curves.json').write_text(json.dumps(summary,indent=1))
    return summary
def plot(cv):
    w,h=790,335
    c=canvas.Canvas(str(OUT/'training.pdf'),pagesize=(w,h),pageCompression=1)
    c.setTitle('Skill-S and SkillOpt | New training runs')
    ink='#173147';grey='#516774';grid='#d9e1e6'
    def label(x,y,t,n,colour=ink,how='left',bold=False):
        c.setFillColor(HexColor(colour))
        c.setFont('Helvetica-Bold' if bold else 'Helvetica',n)
        getattr(c,{'left':'drawString','middle':'drawCentredString','right':'drawRightString'}[how])(x,h-y,t)
    def line(points,col,thickness=1):
        c.setStrokeColor(HexColor(col));c.setLineWidth(thickness)
        p=c.beginPath();p.moveTo(points[0][0],h-points[0][1])
        for x,y in points[1:]:p.lineTo(x,h-y)
        c.drawPath(p)
    nums=[r['selection'] for arm in cv.values() for rows in arm['runs'].values() for r in rows]
    lo=math.floor((min(nums)-.06)*2)/2;hi=math.ceil((max(nums)+.06)*2)/2
    label(12,18,'Selection score  /  higher is better',12,ink,'left',True)
    label(w-14,18,'Light lines: training runs     Bold line: six-run mean',11,grey,'right')
    for side,(name,title,main,pale) in enumerate([('set','Skill-S','#08725d','#88c2b1'),('native','SkillOpt','#9c4c17','#dfb18f')]):
        left=46+side*390;right=left+330;top=70;bottom=274
        X=lambda x:left+(x-3)/33*330
        Y=lambda y:bottom-(y-lo)/(hi-lo)*(bottom-top)
        label(left,48,title,15,main,'left',True)
        info=cv[name]['trend']
        label(right,48,f"Mean   {info['start']:.3f}  to  {info['end']:.3f}",11,ink,'right')
        step=.5 if hi-lo<4 else 1.
        for i in range(round((hi-lo)/step)+1):
            v=lo+step*i
            line([(left,Y(v)),(right,Y(v))],grid,.55)
            label(left-7,Y(v)+3,f'{v:.1f}',9,grey,'right')
        for q in (3,6,12,18,24,30,36):
            label(X(q),290,str(q),10,grey,'middle')
        for rows in [*cv[name]['runs'].values(),cv[name]['mean']]:
            avg=rows is cv[name]['mean']
            path=[]
            for r in rows:
                x=X(r['slot']);y=Y(r['selection'])
                if path:path.append((x,path[-1][1]))
                path.append((x,y))
            line(path,main if avg else pale,2.5 if avg else .85)
            if avg:
                for x,y in path[::2]:
                    c.setFillColor(HexColor(main));c.circle(x,h-y,2.7,stroke=0,fill=1)
    label(w/2,319,'Cumulative skill evaluation opportunities',12,ink,'middle')
    c.showPage();c.save()
if __name__=='__main__':
    cv=series();plot(cv)
    for key,row in cv.items():print(key,row['trend'])

