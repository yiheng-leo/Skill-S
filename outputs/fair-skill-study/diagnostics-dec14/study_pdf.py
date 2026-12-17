"""One rolling report. Rebuild from verified summaries. No network or model calls."""
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.lib.colors import HexColor as color
from pathlib import Path
import json,math,io,statistics as st
from pypdf import PdfReader
D=Path(__file__).resolve().parent
HOME=D.parents[2]
OUTPUT=HOME/'output/pdf/Skill-S-diagnostics.pdf'
def read(name):return json.loads((D/name).read_text())
W,H=860,600
L,R=44,816
for n,file in [('r','Arial'),('b','Arial Bold')]:
    pm.registerFont(TTFont(n,'/System/Library/Fonts/Supplemental/'+file+'.ttf'))
pm.registerFont(TTFont('zh','/System/Library/Fonts/STHeiti Light.ttc',subfontIndex=1))
buf=io.BytesIO()
c=Canvas(buf,pagesize=(W,H),pageCompression=1)
c.setTitle('Skill-S  |  How much search is enough?')
ink='#142d41';muted='#4b6371';teal='#057967';rust='#b85216';blue='#3a58b0'
light='#f1f6f7';rule='#d5e2e4';white='#ffffff';mint='#ddf2eb'
page=0
def text(x,y,s,size=13,face='r',col=ink,align='left',width=None):
    s=str(s)
    wide=pm.stringWidth(s,face,size)
    if width and wide>width:raise ValueError((page,y,s,wide,width))
    k={'left':0,'center':.5,'right':1}[align]
    if (x-k*wide<10 or x+(1-k)*wide>W-10):raise ValueError(('bounds',x,y,s))
    c.setFillColor(color(col));c.setFont(face,size);c.drawString(x-k*wide,H-y,s)
def box(x,y,w,h,col):
    c.setFillColor(color(col));c.rect(x,H-y-h,w,h,stroke=0,fill=1)
def line(x,y,x1,y1,col=rule,w=1):
    c.setStrokeColor(color(col));c.setLineWidth(w);c.line(x,H-y,x1,H-y1)
def para(x,y,w,s,size=13,lead=18,col=ink):
    row=''
    for word in s.split():
        if pm.stringWidth((row+' '+word).strip(),'r',size)>w:
            text(x,y,row,size,'r',col);y+=lead;row=''
        row=(row+' '+word).strip()
    text(x,y,row,size,'r',col)
    return y
def header(section,h,zh):
    global page
    if page:c.showPage()
    page+=1
    box(L,25,23,4,teal)
    text(L+32,31,'SKILL-S     /     '+section,10,'b',teal)
    text(R,31,'DEVELOPMENT STUDY     /     14 DEC 2026',9,'b',muted,'right')
    text(L,72,h,26,'b',ink,width=766)
    text(L,99,zh,14,'zh',muted,width=770)
    line(L,562,R,562)
    text(L,581,'Skill-S    /    TSP, CVRP and online bin packing',10,'r',muted)
    text(R,581,f'RESEARCH NOTES     /     {page:02}',10,'b',muted,'right')
def table(y,headers,rows,widths,highlight=(),hh=30,size=12):
    assert sum(widths)==R-L
    for i,row in enumerate([headers,*rows]):
        hi=(i-1 in highlight)
        box(L,y,R-L,hh,ink if not i else (mint if hi else light if i%2 else white))
        at=L
        for j,(field,w) in enumerate(zip(row,widths,strict=True)):
            text(at+10 if not j else at+w-10,y+hh/2+4,field,size if i else min(size,11.5),
                 'b' if hi or not i or j==0 else 'r',white if not i else teal if hi else ink,
                 'left' if j==0 else 'right',w-18)
            at+=w
        y+=hh
    line(L,y,R,y)
    return y
def note(y,title,words,height=86):
    box(L,y,R-L,height,mint);box(L,y,4,height,teal)
    text(L+17,y+24,title,14,'b',teal,width=730)
    end=para(L+17,y+45,R-L-36,words,12.4,17)
    assert end<y+height-5,(page,end,words)
def figure(x,y,w,h,series,lo,hi,ticks,xs=None,xticks=(1,2,5,10,15,20)):
    xs=xs or list(range(1,len(series[0][1])+1))
    left=x+33;right=x+w-10;bottom=y+h-25;top=y+10
    X=lambda k:left+(k-xs[0])*(right-left)/(xs[-1]-xs[0])
    Y=lambda v:bottom-(v-lo)*(bottom-top)/(hi-lo)
    for k in ticks:
        line(left,Y(k),right,Y(k),muted if k==0 else rule,.65)
        text(left-7,Y(k)+3,str(k),10,'r',muted,'right')
    for k in xticks:
        text(X(k),bottom+17,str(k),10,'b' if k==2 else 'r',teal if k==2 else muted,'center')
    for col,data in series:
        assert all(lo<=v<=hi for v in data)
        for p,q,a,b in zip(xs,xs[1:],data,data[1:]):line(X(p),Y(a),X(q),Y(b),col,1.65)
        for k,v in zip(xs,data):
            c.setFillColor(color(col));c.circle(X(k),H-Y(v),2.25,fill=1,stroke=0)
def label(x,y,col,s):
    line(x,y-4,x+18,y-4,col,2.5);text(x+25,y,s,11,'b',col)
def num(x):return f'{x:.3f}'
a=read('pilot_scores.json');w=read('wording_summary.json')
assert a['depth']==w['depth']==20
labels={'minimal':'Minimal','simple':'Simple','A-strict':'Detailed A   /   strict','B-strict':'Detailed B   /   strict','A-flex':'Detailed A   /   flexible','B-flex':'Detailed B   /   flexible'}
def steps(k,m):return [v[m]['mean'] for v in a['arms'][k]['overall']['curve']]
header('01   INNER SEARCH','When do two drafts give the same result as twenty?',
       '两次就够了吗？这取决于起点。这里比较的是同一条 skill 下的不同程序。')
para(L,126,770,'Each search starts with one skill. The agent writes a program, sees its code and scores, then revises 19 times. We keep the draft with the fewest errors on 28 design cases, then the best mean. Ties favour the earlier draft.',12.6,16)
para(L,163,770,'Minimal gives only a goal. Simple adds a low-cost rule. A and B give pseudocode. Strict asks the agent to follow it exactly. Flexible allows changes.',12,15,muted)
text(L,199,'Score of the retained program on 12 separate cases per problem',14,'b')
rows=[]
for k,name in labels.items():
    q=steps(k,'selection');t=a['arms'][k]['overall']['changes']
    rows.append([name,*[num(q[i-1])for i in (1,2,5,10,20)],f"{t['win']} / {15-t['win']-t['loss']} / {t['loss']}"])
table(210,['Starting text','Draft 1','2','5','10','20','Better / same / worse'],rows,[215,84,78,78,78,78,161],(2,3),28)
para(L,429,772,'Each row averages five seeds on each of three problems. The last column compares drafts 2 and 20 across those 15 searches. A score of zero ties nearest feasible neighbour for routing or Best Fit for bin packing. Higher is better. A failed case scores −100.',12.1,17,muted)
note(477,'What the flat lines tell us','Both strict texts already give detailed steps. None of their 30 searches improved the retained score after draft 2. With minimal guidance, six searches improved. These observations do not establish a universal stopping rule.',75)
header('02   REVISIONS','A flat curve can hide a changing program','新写的程序会变。旧程序更好时，我们会留下它，所以曲线可能不动。')
para(L,132,770,'The orange line shows the new draft, including failed programs. The green line shows the best program kept so far. Both lines use the same 28 design cases. Each point averages 15 searches.',13,18)
label(L,183,rust,'Current draft');label(L+143,183,teal,'Retained program')
for i,(k,h) in enumerate([('A-strict','Detailed A   /   strict'),('minimal','Minimal guidance')]):
    x=L+399*i;text(x,215,h,14,'b')
    data=[(rust,steps(k,'current')),(teal,steps(k,'kept'))]
    lo=math.floor(min(min(v)for _,v in data)/5)*5
    hi=math.ceil(max(max(v)for _,v in data)/5)*5
    figure(x,228,373,167,data,lo,hi,list(range(lo,hi+1,5 if hi-lo<=25 else 10)))
    text(x+193,412,'Draft number',11,'r',muted,'center')
para(L,445,770,'For strict A and B, 16 of 30 searches produced at least one later draft with different scores on the design cases. The agent changed its decisions or made an error. Those changes gave no net improvement on the 12 separate cases.',12.3,17)
note(482,'One concrete failure','In a simple TSP search, the program rejected the current city because it was missing from the unvisited list. That city had already been visited. The same error was still present at draft 20.',70)
header('03   INSTRUCTIONS','Does the wording prevent a better revision?','固定第一稿和反馈，只改一句话，再让 agent 写第二稿。')
para(L,132,772,'We held 30 first drafts and their feedback fixed. For each one we asked the model for a second draft under three instructions. We changed only the sentence about following the pseudocode.',13,18)
m=w['first_fixed']
table(176,['Revision instruction','Code changed','Scores changed','Draft 2 kept','New errors'],
      [[title,*[f'{m[k][q]} / 30'for q in ('different_ast','different_scores','kept2','errors')]] for k,title in [('strict','Follow exactly'),('drop','Remove the sentence'),('flex','Allow changes')]],
      [242,132,143,125,130],(),30)
para(L,317,772,'Code changes ignore whitespace and comments. Score changes compare all 28 design cases. “New errors” counts second drafts with at least one failed case. Only one retained revision improved the score on the 12 separate cases.',12.4,17,muted)
text(L,373,'What happened over 20 drafts?',15,'b')
q=[]
for name,k in [('Follow exactly','strict'),('Remove the sentence','drop'),('Allow changes','flex')]:
    u=w['matched'][k+'-all']
    q.append([name,*[num(u['curves'][str(j)]['retained']['mean']) for j in [2,20]],str(u['net']['win'])+' / 30'])
table(387,['Instruction from the start','After 2','After 20','Searches improved'],q,[298,124,132,218],(),27)
para(L,521,772,'These longer searches began from scratch. Deleting the sentence helped mainly in one seed block. A strict instruction is one possible reason for flat scores, but removing it alone did not reliably fix the problem.',12.3,17)
header('04   EVALUATION NOISE','Where does the score variation come from?','同一份代码重复运行，得分相同。让 agent 重新写代码，就可能得到不同的结果。')
para(L,131,770,'We ran 18 saved programs again without using cached scores. All 720 results matched, including failures. Next we asked the agent to implement the same detailed skill B from scratch. We compared two versions of its wording.',13,18)
text(L,190,'How often did the program make every intended decision?',15,'b')
clar=read('clarify-result.json');aud=read('decision-clarity.json')
rows=[]
for f,name in [('tsp','TSP'),('cvrp','CVRP'),('bp','Bin packing')]:
    rows.append([name,*[str(aud[f+'-'+q]['counts']['match'])+' / 24'for q in ('old','clear')],
      *[num(clar[f][q]['sd'])for q in ('old','clear')]])
table(205,['Problem','Original','Clarified','Original SD','Clarified SD'],rows,[180,142,142,154,154],(),30)
para(L,348,772,'Each pair used the same requested seed. Each program had to match every action on all 12 cases. SD measures the spread of the 24 average scores. A small SD means the scores are similar across fresh searches.',12.3,17,muted)
para(L,400,772,'For TSP, we made one distinction explicit. Simulate the rest of the route at every stop. The shortcut of simulating only at the depot applies when the problem has customer demands. For bin packing, we clarified how the fresh bin enters the calculation.',12.8,18)
note(467,'Consistency and quality are separate questions','The clarified TSP rule was reproduced in 24 out of 24 searches. One original implementation actually scored higher than that rule. Following a skill exactly can make results more predictable while limiting exploration.',84)
header('05   CHECKS','What else helped at the same budget?','同样的调用次数，可以反复改一份程序，也可以从头写几次，再挑出一份。')
text(L,139,'A. Spend the calls on revisions or fresh starts',15,'b')
r=a['replay']
table(153,['Total drafts','One search','Two searches','More restarts'],
  [[str(b),f"1 × {b}      {num(r['1x'+str(b)]['overall'])}",f"2 × {b//2}      {num(r['2x'+str(b//2)]['overall'])}",f"{key.replace('x',' × ')}      {num(r[key]['overall'])}"]for b,key in [(10,'5x2'),(20,'4x5')]],
  [151,200,204,217],(),30)
para(L,267,772,'Five searches of two drafts each averaged 5.560. One search of ten averaged 3.570. We chose a single program on the design cases and scored it on separate cases. The same five seeds were reused in all possible groups. These groups overlap, so this is an exploratory comparison.',12.5,17)
text(L,341,'B. Add two examples to the clarified bin packing instructions',15,'b')
e=read('examples/summary.json')
table(355,['New trial','Original','Clarified','Ordinary examples','Targeted examples'],
   [['Exact matches',*[str(e[k]['matches'])+' / 24' for k in ('old','clear','ordinary','contrast')]],
    ['Mean score',*[num(e[k]['mean']) for k in ('old','clear','ordinary','contrast')]]],[155,121,129,177,190],(),29)
para(L,467,772,'We ran 24 fresh seed pairs and checked 40 new item streams. The targeted examples expose two common mistakes. They produced 16 matches, compared with 14 for ordinary examples and 18 for clarification alone. We found no clear advantage from adding examples. All four averages were below Best Fit.',12.6,18)
def close():
    c.showPage();c.save()
    assert len(PdfReader(io.BytesIO(buf.getvalue())).pages)==page
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    tmp=OUTPUT.with_suffix('.part')
    tmp.write_bytes(buf.getvalue());tmp.replace(OUTPUT)
    print(page,OUTPUT)
if __name__=='__main__':close()

