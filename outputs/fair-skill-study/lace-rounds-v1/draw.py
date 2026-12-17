"""Training plot. Common axis for the four variants. Six individual runs behind each mean."""
from analyze_rounds import read,DIR,avg,names
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas
from pathlib import Path
import csv, math
def get():
    vals={}
    rows=[]
    for a in names[2:]:
        series=[]
        for seed in (701,702,703,801,802,803):
            h=read(f'history/{seed}/{a}/g5.json')
            v=[q['selection'] for q in h['rounds']]
            series.append(v);rows.append([a,seed,*v])
        vals[a]=dict(runs=series,mean=list(map(avg,zip(*series))))
        if (DIR/'results.json').is_file():assert vals[a]['mean']==read('results.json')['curves'][a]['mean']
    with (DIR/'training.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['method','seed',0,1,2,3,4,5]);writer.writerows(rows)
    return vals
def plot(c,x0,y0,w,h,vals):
    ink='#142D43';green='#076B60';line='#D9E2E7';muted='#4B6576'
    c.saveState();c.translate(x0,y0);c.scale(w/614,h/386)
    def text(x,y,s,n=11,color=ink,bold=False,pos='left'):
        c.setFillColor(HexColor(color));c.setFont('Helvetica-Bold' if bold else 'Helvetica',n)
        {'left':c.drawString,'mid':c.drawCentredString,'right':c.drawRightString}[pos](x,386-y,s)
    def seg(a,b,u,v,col,weight):
        c.setStrokeColor(HexColor(col));c.setLineWidth(weight);c.line(a,386-b,u,386-v)
    def series(points,col,weight):
        p=c.beginPath();p.moveTo(points[0][0],386-points[0][1])
        for x,y in points[1:]:p.lineTo(x,386-y)
        c.setStrokeColor(HexColor(col));c.setLineWidth(weight);c.setLineJoin(1);c.drawPath(p,stroke=1,fill=0)
    values=[y for q in vals.values() for v in q['runs'] for y in v]
    ymin=math.floor((min(values)-.02)*2)/2
    ymax=math.ceil((max(values)+.015)*2)/2
    labels=['Original Skill-S','Skill-S + LR','Skill-S + SYN','Skill-S + LR + SYN']
    colors=['#304C69','#B8512F','#5D4D9A','#087466']
    text(1,13,'Selection score',12,ink,True)
    seg(337,9,357,9,'#A5BBC6',1.4);text(363,13,'Individual seed',10.7,muted)
    seg(473,9,493,9,green,2.9);text(499,13,'Mean of six seeds',10.7,muted)
    for j,(a,entry) in enumerate(vals.items()):
        x=(j%2)*312+37;y=62+(j//2)*164;dy=105;dx=250
        def Y(t):return y+dy-dy*(t-ymin)/(ymax-ymin)
        def X(t):return x+t*dx/5
        col=colors[j]
        text(x-1,y-17,labels[j],12,col,True)
        text(x+dx+1,y-17,'%.3f'%entry['mean'][-1],12,col,True,'right')
        for u in range(int(2*(ymax-ymin))+1):
            s=ymin+u*.5
            seg(x,Y(s),X(5),Y(s),line,.7);text(x-8,Y(s)+3,'%.1f'%s,10,muted,False,'right')
        for v in entry['runs']:
            series([(X(i),Y(t)) for i,t in enumerate(v)],'#B7C9D2',1.25)
        v=entry['mean']
        pts=[(X(i),Y(t)) for i,t in enumerate(v)]
        series(pts,col,2.45)
        for i,(xx,yy) in enumerate(pts):
            c.setFillColor(HexColor(col));c.circle(xx,386-yy,2.6,fill=1,stroke=0)
            text(xx,y+dy+16,str(i),10.4,muted,False,'mid')
    text(307,379,'Outer generation   (0 = starting set)',11.8,ink,True,'mid')
    c.restoreState()
if __name__=='__main__':
    import pypdfium2 as pdf
    v=get()
    path=DIR/'training.pdf'
    c=Canvas(str(path),pagesize=(650,426));c.setTitle('Skill-S | Selection scores by generation')
    plot(c,18,20,614,386,v);c.showPage();c.save()
    doc=pdf.PdfDocument(str(path))
    doc[0].render(scale=2.5).to_pil().save(DIR/'training.png')
    for k,q in v.items():print(k,[round(u,4) for u in q['mean']])

