"""Bilingual PDF layout used by the Skill-S experiment reports."""
import re
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ACCENT = '#11665D'
INK = '#15313B'
MUTED = '#4C6570'
LINE = '#D9E2E3'
PALE = '#E6F2EF'
CJK = re.compile(r'[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]')
TOKENS = re.compile(r'\s+|[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]|[^\s\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]+')
W, H = A4
L, R = 40, W-40


def register_fonts():
    for name, path, idx in (
        ('Text','Supplemental/Arial.ttf',0), ('Bold','Supplemental/Arial Bold.ttf',0),
        ('Head','Supplemental/Georgia Bold.ttf',0), ('Hanzi','STHeiti Light.ttc',1),
    ):
        pdfmetrics.registerFont(TTFont(name, '/System/Library/Fonts/'+path, subfontIndex=idx))


class Pages:
    def __init__(self, dest, run):
        self.pdf = Canvas(str(dest), pagesize=A4)
        self.pdf.setTitle('Skill-S | Smoke-compare')
        self.run = run
        self.n = 0
        self.y = 0

    def words(self, string, font, size):
        for tok in TOKENS.findall(string):
            face = 'Hanzi' if CJK.fullmatch(tok) else font
            yield tok, face, pdfmetrics.stringWidth(tok, face, size)

    def text(self, x, y, s, size=11, font='Text', color=INK, right=R):
        cursor = self.pdf.beginText(x, H-y)
        cursor.setFillColor(HexColor(color))
        width = 0
        for t, face, dw in self.words(str(s),font,size):
            cursor.setFont(face,size); cursor.textOut(t); width += dw
        if x+width > right+0.25:
            raise ValueError(f'Text exceeds its column ({s})')
        self.pdf.drawText(cursor)

    def para(self, s, size=11.5, color=INK, font='Text', gap=10):
        row = ''; width = 0
        for t, _, dw in self.words(s, font, size):
            if row and width+dw>R-L:
                self.text(L,self.y,row.rstrip(),size,font,color)
                self.y += size*1.45
                row = ''; width = 0
            if row or t.strip():
                row += t; width += dw
        if row:
            self.text(L,self.y,row.rstrip(),size,font,color); self.y+=size*1.45
        self.y += gap
        self.fit()

    def fit(self):
        if self.y > H-45:
            raise ValueError(f'Reflow needed on page {self.n} at {self.y:.1f}')

    def h2(self, s):
        self.y += 6
        self.para(s, 16, INK, 'Bold', 5)

    def rule(self, y):
        self.pdf.setStrokeColor(HexColor(LINE));self.pdf.line(L,H-y,R,H-y)

    def rect(self,x,y,w,h,col):
        self.pdf.setFillColor(HexColor(col));self.pdf.rect(x,H-y-h,w,h,fill=1,stroke=0)

    def start(self, title, translation):
        if self.n:
            self.pdf.showPage()
        self.n+=1
        anchor=f'page-{self.n}'
        self.pdf.bookmarkPage(anchor)
        self.pdf.addOutlineEntry(title,anchor,level=0)
        self.text(L,41,'Skill-S   /   Experiment report   实验报告',11,'Bold',ACCENT)
        self.rule(53);self.rule(H-35)
        self.text(L,H-20,self.run,8,'Text',MUTED)
        self.text(R-10,H-20,str(self.n),9,'Bold',MUTED)
        self.text(L,96,title,25,'Head');self.text(L,123,translation,13,'Text',ACCENT)
        self.y=157

    def table(self, headers, rows, widths, boldlast=False, height=24):
        x=L; self.rect(L,self.y-14,R-L,height,ACCENT)
        if abs(sum(widths)-(R-L))>0.01:raise ValueError('Table widths')
        for name,dw in zip(headers,widths,strict=True):
            self.text(x+5,self.y+2,name,10,'Bold','#FFFFFF',x+dw-3);x+=dw
        self.y+=height
        for i,record in enumerate(rows):
            if i%2==0:self.rect(L,self.y-14,R-L,height,'#F1F5F5')
            x=L
            for value,dw in zip(record,widths,strict=True):
                self.text(x+5,self.y+2,str(value),10.7,'Bold' if boldlast and i==len(rows)-1 else 'Text',INK,x+dw-3);x+=dw
            self.y+=height
        self.y+=9;self.fit()

    def finish(self):
        self.pdf.showPage();self.pdf.save()


