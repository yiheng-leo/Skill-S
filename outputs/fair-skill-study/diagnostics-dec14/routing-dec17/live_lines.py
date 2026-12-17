"""Paired training curves from the two optimizers' own saved programs. No model calls."""
from pathlib import Path
import sys,subprocess,shutil,io,os,tempfile,json,math
from statistics import fmean
ROOT=Path(__file__).resolve().parent
OUT=ROOT.parents[3]/'output'/'figures'
PNG=OUT/'Skill-S-routing-H20-training.png'
os.umask(0o077)
def collect(seed):
    from preview36 import Study,STARTS,read,native_chain,rows,set20,BASE
    data={}
    for a in STARTS:
        s=Study(seed,a)
        p=s.p/'set'
        count=len(list(p.glob('g???.json')))
        q=min(21,count)
        for j in range(3):
            n=s.p/'opt'/str(j)/'native'
            docs=read(n/'history.json')
            slow=1
            while (n/'slow_update'/f'epoch_{slow+1:02d}'/'slow_result.json').exists():slow+=1
            q=min(q,len(docs)//2,slow)
        assert q>1
        chains=[native_chain(s,j,q)for j in range(3)]
        selected=rows(s,'set',q)['teams']
        starters=selected[0][0]['tags']
        assert starters==[t[0]['tag']for t in chains]
        common=[s.get(name)for name in starters]
        assert len({t['skill']for t in common})==1 and len(starters)==3
        base=fmean(fmean(t['selection'])for t in common)
        steps=[[3,base,base]]
        for i in range(q):
            set_team=selected[i]
            x=set20.cube(s,set_team)
            assert x.shape==(3,3,80)
            mine=float(x[:,:,56:].mean(1).max(0).mean())
            ref=read(p/f'g{i:03d}.json')
            assert abs(mine-ref['selection'])<1e-10 and ref['cap']==9*(i+1)
            ids=[t[i*3+2]['tag']for t in chains]
            opts=[s.get(key)['selection']for key in ids]
            assert len(opts)==3 and all(len(v)==24 for v in opts)
            baseline=fmean(max(z)for z in zip(*opts,strict=True))
            if i==3 and seed==91801:
                frozen=read(BASE/a/'freeze.json')
                assert [t[11]['skill']for t in chains]==frozen['docs']['opt']
                assert [m['skill']for m in set_team]==frozen['docs']['set']
            steps.append([9*(i+1),mine,baseline])
        data[a]=steps
    return data
def render(seed,series):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.colors import HexColor
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for nick,f in [('reg','Arial'),('bold','Arial Bold')]:
        pdfmetrics.registerFont(TTFont(nick,'/System/Library/Fonts/Supplemental/'+f+'.ttf'))
    w,h=1040,475
    font='#102F45';slate='#476177';grid='#D8E3E9';subtle='#EEF4F7';teal='#00786D';orange='#C05014'
    OUT.mkdir(parents=True,exist_ok=True)
    data=io.BytesIO();can=Canvas(data,pagesize=(w,h));can.setTitle('Skill-S and SkillOpt training progress')
    def label(x,y,s,size=13,color=font,bold=False,align='left'):
        ff='bold'if bold else 'reg'
        can.setFillColor(HexColor(color));can.setFont(ff,size)
        off=pdfmetrics.stringWidth(s,ff,size)*{'left':0,'center':.5,'right':1}[align]
        assert x-off>=0 and x-off+pdfmetrics.stringWidth(s,ff,size)<w
        can.drawString(x-off,h-y,s)
    def segment(points,c,width=1):
        can.setStrokeColor(HexColor(c));can.setLineWidth(width)
        can.setLineJoin(1);can.setLineCap(1);path=can.beginPath()
        path.moveTo(points[0][0],h-points[0][1])
        for a,b in points[1:]:path.lineTo(a,h-b)
        can.drawPath(path)
    def node(x,y,c,box=False):
        can.setFillColor(HexColor(c));can.setStrokeColor(HexColor('#FFFFFF'));can.setLineWidth(1.15)
        if box:can.rect(x-3.8,h-y-3.8,7.6,7.6,stroke=1,fill=1)
        else:can.circle(x,h-y,4.35,stroke=1,fill=1)
    label(33,37,'Training progress on 24 selection maps',24,font,True)
    label(34,60,'Seed '+str(seed-91800)+'   /   12 TSP  +  12 CVRP     /     Set score, higher is better',13,slate)
    for j,(x,name,c)in enumerate([(758,'Skill-S',teal),(880,'SkillOpt',orange)]):
        segment([(x,37),(x+32,37)],c,2.8);node(x+16,37,c,j)
        label(x+40,42,name,15,c,True)
    segment([(34,77),(w-34,77)],grid)
    for col,(a,points)in enumerate(series.items()):
        X=34+500*col;L=X+41;R=X+418;top=131;bottom=353
        label(X,109,a.title()+' start',17,font,True)
        label(X+467,109,'Through '+str(points[-1][0])+' evaluations',12,slate,False,'right')
        vals=[r[i]for r in points for i in (1,2)]
        stride=next(v for v in [.1,.2,.25,.5,1,1.5,2,3,4,5,8,10,15,20,25,40,50,100,200]if v*6>=(max(vals)-min(vals)))
        mn=math.floor(min(vals)/stride-.20)*stride
        mx=math.ceil(max(vals)/stride+.20)*stride
        Y=lambda v:bottom-(bottom-top)*(v-mn)/(mx-mn)
        Xv=lambda u:L+(R-L)*(u-3)/(points[-1][0]-3)
        for idx in range(round((mx-mn)/stride)+1):
            v=mn+stride*idx
            segment([(L,Y(v)),(R,Y(v))],grid,.85)
            label(L-11,Y(v)+4,f'{v:.2f}'.rstrip('0').rstrip('.'),12,slate,False,'right')
        stride_x=max(1,math.ceil((len(points)-2)/9))
        for j,r in enumerate(points):
            if j==1 and Xv(9)-L<18:continue
            if j not in (0,len(points)-1) and ((j-1)%stride_x or len(points)-1-j<.85*stride_x):continue
            label(Xv(r[0]),bottom+21,str(r[0]),12,slate,False,'center')
        last=[Y(points[-1][j])for j in (1,2)]
        if abs(last[1]-last[0])<18:
            lo=min(range(2),key=lambda n:last[n]);mid=fmean(last)
            last[lo]=mid-9;last[1-lo]=mid+9
        left=Y(points[0][1])
        can.saveState()
        can.setDash([3,3])
        segment([(L,top),(L,left)],'#9DB2BC',1.)
        can.restoreState()
        for j,c in enumerate([teal,orange],1):
            xy=[(Xv(d[0]),Y(d[j]))for d in points[1:]]
            can.saveState()
            can.setDash([3,3])
            segment([(L,left),xy[0]],c,1.45)
            can.restoreState()
            segment(xy,c,2.85)
            for x,y in xy:node(x,y,c,j==2)
            label(R+9,last[j-1]+4.6,f'{points[-1][j]:.2f}',13.6,c,True)
        node(L,left,font)
        label(L+12,left+4.2,'S0  '+f'{points[0][1]:.2f}',12.4,font,True)
        label((L+R)/2,402,'Cumulative evaluation opportunities',13,font,True,'center')
    segment([(34,420),(w-34,420)],grid)
    label(34,441,'At 3, S0 is one shared skill averaged over the same three searches. The dashed lines lead to the first three-skill Set score at 9.',12,slate)
    label(34,459,'Skill-S averages three implementations per skill. SkillOpt keeps one per chain. Both curves end at the last shared checkpoint.',12,slate)
    can.save()
    cmd=shutil.which('pdftoppm') or '/opt/homebrew/bin/pdftoppm'
    r=subprocess.run([cmd,'-r','144','-singlefile','-png','-'],input=data.getvalue(),stdout=subprocess.PIPE,check=True)
    assert r.stdout.startswith(b'\x89PNG')
    t=PNG.with_suffix('.writing')
    t.write_bytes(r.stdout);t.replace(PNG)
    print(PNG)
if __name__=='__main__':
    k=int(sys.argv[1])
    if len(sys.argv)>2:render(k,json.load(sys.stdin))
    else:
        assert shutil.disk_usage(ROOT).free>40.25*2**30
        scores=collect(k)
        for a,pts in scores.items():print(a,pts[0],pts[-1])
        host=Path(os.environ.get('SKILL_S_PDF_PYTHON',sys.executable))
        subprocess.run([str(host),'-B',__file__,sys.argv[1],'render'],input=json.dumps(scores).encode(),check=True)

