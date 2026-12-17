"""Typesetting helpers for the one A/B/C report, with searchable bilingual text."""
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
import numpy as np
from pypdf import PdfReader
import os,csv,re,math,statistics as st,time,io,shutil
HERE=Path(__file__).resolve().parent
HOME=HERE.parents[3]
TMP=HOME/'tmp'/'pdfs'/'skill-s-abc'
TMP.mkdir(parents=True,exist_ok=True)
OUT=HOME/'output'
PDF=OUT/'pdf'/'Skill-S-ABC.pdf'
W,H=880,622
L,R=43,837
span=R-L
ink='#112F45';muted='#485F72';teal='#006E63';rust='#B64B12';blue='#1463AF';accent='#1679A6'
line='#CFDDE4';pale='#F1F6F8';mint='#E3F4F0';wh='#FFFFFF';steel='#315369';yell='#FFF1DE'
for n,file in [('r','Arial'),('b','Arial Bold')]:
    pm.registerFont(TTFont(n,'/System/Library/Fonts/Supplemental/'+file+'.ttf'))
pm.registerFont(TTFont('zh','/System/Library/Fonts/STHeiti Light.ttc',subfontIndex=1))
pm.registerFont(TTFont('zhb','/System/Library/Fonts/STHeiti Medium.ttc',subfontIndex=1))
def load(name):
    with (HERE/'tables'/(name+'.csv')).open()as f:return list(csv.DictReader(f))
def f(x,dec=2,plus=False):
    v=float(x);v=0. if abs(v)<.5*10**(-dec) else v
    return (('+'if plus and v>0 else '')+f'{v:.{dec}f}')
def d(x,dec=2):return f(x,dec,True)
def M(x):return f'{int(x)/1e6:.2f} M'
def calc(tokens,size,bold=False):
    g=[]
    for frag in re.findall(r'[\x00-\x7f]+|[^\x00-\x7f]+',str(tokens)):
        if frag.isascii():font='b'if bold else 'r'
        else:font='zhb'if bold else 'zh'
        g.append((font,frag,pm.stringWidth(frag,font,size)))
    return g
def width(text,size,bold=False):return sum(z[2]for z in calc(text,size,bold))
def row(t,vals):return [t]+list(vals)
def sizeOf(p):
    a=ImageReader(str(p));w,h=a.getSize();return w,h
class Doc:
    def __init__(self):
        self.buf=io.BytesIO()
        self.c=Canvas(self.buf,pagesize=(W,H),pageCompression=1)
        self.c.setTitle('Skill-S  /  Matched-budget experiments A, B and C')
        self.c.setAuthor('Skill-S research project')
        self.c.setSubject('Set score, complementarity, budget and skill generation across six paired seeds')
        self.n=0;self.runs=[]
    def tx(self,x,y,text,size=13,b=False,col=ink,align='left',w=None):
        g=calc(text,size,b)
        full=sum(v for _,_,v in g)
        if w and full>w+.3:raise ValueError(('width',self.n,y,text,round(full,1),w))
        x-=full*{'left':0,'right':1,'center':.5}[align]
        assert x>=8 and x+full<=W-8 and 9<y<H-6,(x,full,y,text)
        self.c.setFillColor(HexColor(col))
        for face,frag,length in g:
            self.c.setFont(face,size)
            self.c.drawString(x,H-y,frag);x+=length
        self.runs.append(str(text))
        return full
    def rect(self,x,y,w,h,col):
        assert x>=0 and y>=0 and x+w<=W+.01 and y+h<=H+.01
        self.c.setFillColor(HexColor(col));self.c.rect(x,H-y-h,w,h,stroke=0,fill=1)
    def rule(self,y,x=L,x1=R,col=line,thick=.75):
        self.c.setStrokeColor(HexColor(col));self.c.setLineWidth(thick);self.c.line(x,H-y,x1,H-y)
    def text(self,y,t,size=13.4,b=False,col=ink,x=L,w=span):
        self.tx(x,y,t,size,b,col,w=w)
    def lines(self,y,strings,size=13.3,gap=21,col=ink,x=L,w=span):
        for i,t in enumerate(strings):self.tx(x,y+i*gap,t,size,False,col,w=w)
        return y+gap*len(strings)
    def note(self,y,strings,h=60,size=13.2,color=mint,accent=teal):
        self.rect(L,y,span,h,color);self.rect(L,y,3,h,accent)
        dy=20
        self.lines(y+h/2+size*.32-(len(strings)-1)*dy/2,strings,size,dy,ink,L+15,span-28)
        return y+h
    def image(self,p,x,y,w=span):
        a,b=sizeOf(p);h=w*b/a
        assert y+h<=580 and x>=10 and x+w<=W-10
        self.c.drawImage(str(p),x,H-y-h,width=w,height=h)
        return y+h
    def tbl(self,y,heads,rows,parts,highlight=(),rh=27,sz=12.4,hs=11.8,left=1,marks=None):
        # parts are column weights. Tables are left-aligned for labels and right-aligned for numbers.
        assert len(parts)==len(heads) and all(len(r)==len(parts) for r in rows)
        widths=[span*n/sum(parts) for n in parts]
        for i,r in enumerate([heads]+rows):
            key=i-1
            face=i==0 or key in highlight
            bg=ink if i==0 else mint if key in highlight else pale if i%2==0 else wh
            fg=wh if i==0 else teal if key in highlight else ink
            self.rect(L,y+i*rh,span,rh,bg)
            x=L;size=hs if i==0 else sz
            for j,t in enumerate(r):
                align='left'if j<left else 'right'
                off=x+8 if j<left else x+widths[j]-8
                chosen=(marks or {}).get((key,j),fg)
                self.tx(off,y+(i+.5)*rh+.335*size,str(t),size,face or j==0,chosen,align=align,w=widths[j]-14)
                x+=widths[j]
        y+=rh*(len(rows)+1)
        self.rule(y);return y
    def start(self,topic,title,subtitle):
        if self.n:self.c.showPage()
        self.n+=1
        self.rect(0,0,W,4,teal)
        self.tx(L,32,'SKILL-S    /    '+topic.upper(),10.9,True,teal)
        self.tx(R,32,'TSP     /     CVRP     /     Online bin packing',10.8,True,muted,'right')
        self.tx(L,71,title,24,True,w=span)
        self.tx(L,99,subtitle,13.3,False,muted,w=span)
        self.rule(589)
        self.tx(L,607,'Matched budgets    /    6 paired seeds    /    120 shared confirmation instances',10.4,False,muted)
        self.tx(R,607,f'A   B   C      /     {self.n:02d}',10.3,True,teal,'right')
        self.c.bookmarkPage('sec'+str(self.n));self.c.addOutlineEntry(topic,'sec'+str(self.n))
    def link(self,x,y,label,url,sz=10.7):
        w=self.tx(x,y,label,sz,True,teal)
        self.rule(y+2,x,x+w,teal,.45)
        self.c.linkURL(url,(x,H-y-3,x+w,H-y+sz),relative=0,thickness=0)
        return x+w+24
    def finalize(self,path=PDF):
        self.c.save()
        blob=self.buf.getvalue()
        reader=PdfReader(io.BytesIO(blob))
        assert len(reader.pages)==self.n
        s='\n'.join(page.extract_text()for page in reader.pages)
        assert 'SKILL-S' in s and '\uFFFD'not in s
        assert shutil.disk_usage(HERE).free>40.25*2**30
        path.parent.mkdir(exist_ok=True,parents=True)
        temp=path.with_suffix('.writing')
        temp.write_bytes(blob);temp.replace(path)
        print(path.name,self.n,'pages',len(blob),'bytes',len(s),'chars')
def setting(doc):
    doc.start('Design    /    one common start','只留 3 条 skill，为什么会评估 144 次',
              '一个 seed 代表一次完整训练。每种方法从同一条 S0 开始，训练完都只交 3 条 skill。模型为 DeepSeek V4 Flash FP8。')
    doc.text(132,'从 S0 得到最初的 3 条',15.2,True,teal)
    doc.lines(155,[
      'S0    优先选眼前代价低的合法动作。若两种选法差不多，给以后多留选择。只看已知信息，检查动作是否合法。',
      '把 S0 记为 A。LS 和 CS 各从 A 提出一条，得到 B 和 C。之后按固定安排使用 LS、CS、LR、SYN，每代提 3 条。'],12.4,20)
    doc.text(207,'Outer loop    /    每代试 3 条新的，从 6 条里留 3 条',14.7,True,teal)
    doc.lines(231,[
      '第 1 代    原有 A、B、C，再试 D、E、F。假设留下 A、D、F。到这里试过 6 条，手里只留 3 条。',
      '第 2 代    用 A、D、F 加上新来的 G、H、I，再从这 6 条里留 3 条。累计试过 9 条。文字重复也计一次候选。',
      '选哪三条    先减少程序失败，再看它们各自能补上哪些题，以及换一份实现后还能不能做好这些题。'],12.45,20)
    doc.text(302,'Inner loop    /    每条候选都从头独立评估 2 次',14.7,True,teal)
    doc.lines(324,[
      '给 agent 一条 skill。TSP 写第一稿 H1，在 28 道 design 题上看反馈，再写 H2。先比失败次数，再比平均分。',
      '保留较好的一稿，做另外 12 道 selection 题。CVRP、bin packing 各走同样流程。三个问题全做完，才算 1 次评估。'],12.45,20)
    doc.tbl(361,['每个 seed 的预算','Skill-S 累计候选','Skill-S 评估次数','SkillOpt 评估机会','SkillOpt epochs','最后保留'],
       [[str(k)+' 次','3 + '+str(k//6-1)+' × 3 = '+str(k//2),str(k//2)+' × 2 = '+str(k),'3 × '+str(k//3)+' = '+str(k),str(k//9),'各 3 条']for k in (36,72,144)],
       [1.28,1.52,1.42,1.42,1.14,.84],highlight={2},rh=25.2,sz=12.1,hs=11.25)
    doc.lines(483,[
      'SkillOpt 从 S0 开始训练 3 条独立 chains，每条最后交 1 条。预算为 144 时，每条 chain 有 48 次机会。',
      '预算为 36 时，每条有 1 次初评、8 次 fast 和 3 次 slow。按默认 4 epochs、batch size 40，每轮从 84 题轮取 80 题。',
      '36 是本研究的预算。改成 8 或 16 epochs 都重新训练，因为编辑幅度随总轮数变化。每次评估最多写 6 版代码。',
      '表里的次数只算训练。训练后用 3 条 skill 重新写程序，做同样的 120 道新题。这笔测试成本另计。'],12.08,19)
    doc.link(L,570,'SkillOpt, p. 8','https://arxiv.org/pdf/2605.23904#page=8')
    doc.link(L+130,570,'Microsoft SkillOpt, 1729976','https://github.com/microsoft/SkillOpt/tree/1729976294d07511131d391063da5fce22353d60')
    doc.link(L+330,570,'GEPA, Appendix E','https://arxiv.org/pdf/2507.19457#page=27')
if __name__=='__main__':
    q=Doc();setting(q);q.finalize(TMP/'settings-check.pdf')
