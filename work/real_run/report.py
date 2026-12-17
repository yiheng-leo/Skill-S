"""Write a short English / Simplified Chinese report from a completed Skill-S run."""
import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path
from statistics import fmean, median

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

FAMILIES = ('tsp', 'cvrp', 'bp')
LABELS = {'tsp': 'TSP', 'cvrp': 'CVRP', 'bp': 'Bin packing'}
NAMES = {'tsp': 'TSP 旅行商路线', 'cvrp': 'CVRP 配送路线', 'bp': 'Bin packing 装箱'}
ACCENT = '#11665D'
INK = '#15313B'
MUTED = '#4C6570'
LINE = '#D9E2E3'
PALE = '#E6F2EF'
# A unique-winner cell also carries a printed letter.
SWATCH = ['#BFE1CE', '#E8CF90', '#C0D3E9', '#ECC7BF', '#D1C4E0',
          '#D1DD9D', '#ACDCE1', '#EAC5D6', '#D7C9B7', '#BFCAD6']
CJK = re.compile(r'[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]')
TOKENS = re.compile(r'\s+|[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]|[^\s\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]+')
W, H = A4
L, R = 40, W-40
TOL = 1e-8


def read_json(path):
    return json.loads(path.read_text())


def mean(values):
    seq = list(values)
    return fmean(seq) if seq and all(x is not None for x in seq) else None


def fmt(value, digits=2):
    return 'n/a' if value is None else f'{value:+.{digits}f}%'


def diff(a, b):
    return 'n/a' if a is None or b is None else f'{a-b:+.2f}'


def register_fonts():
    for name, path, idx in (
        ('Text','Supplemental/Arial.ttf',0), ('Bold','Supplemental/Arial Bold.ttf',0),
        ('Head','Supplemental/Georgia Bold.ttf',0), ('Hanzi','STHeiti Light.ttc',1),
    ):
        pdfmetrics.registerFont(TTFont(name, '/System/Library/Fonts/'+path, subfontIndex=idx))


class Pages:
    def __init__(self, dest, run):
        self.pdf = Canvas(str(dest), pagesize=A4)
        self.pdf.setTitle('Skill-S | Ten skills on new problems')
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

    def link(self, label, url):
        size=10.7
        self.text(L,self.y,label,size,'Bold',ACCENT)
        width=pdfmetrics.stringWidth(label,'Bold',size)
        self.pdf.linkURL(url,(L,H-self.y-3,L+width,H-self.y+size),relative=0,thickness=0)
        self.y+=19

    def finish(self):
        self.pdf.showPage();self.pdf.save()


def winners(cols):
    rows = []
    for values in zip(*cols.values(),strict=True):
        valid = [v for v in values if v is not None]
        best = min(valid) if valid else None
        win = [k for k,v in zip(cols,values,strict=True)
               if v is not None and math.isclose(v,best,rel_tol=1e-12,abs_tol=TOL)]
        rows.append((best,win))
    return rows


def length_detail(config,key):
    val=config[key]
    if isinstance(val,dict):return [val[f] for f in FAMILIES]
    return list(val)


def data(rundir):
    conf=read_json(rundir/'config.json')
    sm=read_json(rundir/'summary.json')
    hist=sm.get('selection_history')
    if hist is None: hist=read_json(rundir/'history.json')
    final=sm['final_ids']
    single=sm['best_single_id']
    gaps=sm['test_gaps']
    return conf, sm, hist, final, single, gaps



def describe_repeat_spread(run_dir, final, repeat_count):
    """Median range across complete skill-case triplets on the common selection split."""
    ranges = {f: [] for f in FAMILIES}
    incomplete = 0
    for skill in final:
        for f in FAMILIES:
            arrays = []
            for j in range(repeat_count):
                path = run_dir/'skills'/skill/f/f'replica-{j}'/'result.json'
                if not path.is_file():
                    return None
                arrays.append(read_json(path)['selection_gaps'])
            for column in zip(*arrays, strict=True):
                if any(x is None for x in column):
                    incomplete += 1
                else:
                    ranges[f].append(max(column)-min(column))
    if not any(ranges.values()):
        return None
    amounts = ', '.join(f'{LABELS[f]} {median(a):.2f}' if a else f'{LABELS[f]} n/a'
                        for f,a in ranges.items())
    return (f'Across selection cases and final skills, the typical spread (median of highest minus '
            f'lowest gap across three designs) was {amounts} percentage points. '
            f'{incomplete} skill-case combinations missed at least one valid design and were omitted from the spread.')

def build(rundir, out):
    register_fonts()
    cfg,sm,history,final,single,gaps=data(rundir)
    if single not in final: raise ValueError('Selected individual missing from final set')
    alpha={k:chr(65+i) for i,k in enumerate(final)}
    per_family={f:winners({k:gaps[k][f] for k in final}) for f in FAMILIES}
    bests={f:[score for score,_ in per_family[f]] for f in FAMILIES}
    by_family={f:mean(bests[f]) for f in FAMILIES}
    setmean=mean(by_family.values())
    individual={f:mean(gaps[single][f]) for f in FAMILIES}
    individualmean=mean(individual.values())
    sizes={f:len(v) for f,v in bests.items()}
    total=sum(sizes.values())
    improved=sum(v is not None and b is not None and b-v>TOL for f in FAMILIES
                 for v,b in zip(bests[f],gaps[single][f],strict=True))
    rescued=sum(v is not None and b is None for f in FAMILIES
                for v,b in zip(bests[f],gaps[single][f],strict=True))
    wins=Counter(ids[0] for f in FAMILIES for _,ids in per_family[f] if len(ids)==1)
    ties=sum(len(ids)>1 for arr in per_family.values() for _,ids in arr)
    uncovered=sum(not ids for arr in per_family.values() for _,ids in arr)
    controls=read_json(rundir/'three-controls.json')
    diagnostic=read_json(rundir/'three-controls-test.json')
    controlscores=diagnostic['test_metrics']
    comparison=diagnostic['ten_vs']['joint_three']['all']
    doc=Pages(out,rundir.name)
    doc.start('Did the skill set help?', '十份技能一起用，能在多少道新题上有所帮助？')
    doc.para(f'The search kept {len(final)} skills. On {improved} of {total} new test cases, another skill beat skill {alpha[single]}, the strongest individual chosen before testing.',15,INK,'Bold')
    if rescued:
        doc.para(f'On {rescued} additional cases the set returned a score while the chosen single skill lacked three valid designs.')
    doc.para('每道题都比较各份技能的三次平均成绩，再取其中的最好成绩。下表比较的是整组技能与选拔阶段排名第一的单个技能。',11,ACCENT)
    doc.h2('Scores on new tests  新题成绩')
    rows=[[NAMES[f],sizes[f],fmt(individual[f]),fmt(by_family[f])] for f in FAMILIES]
    rows.append(['Equal family weight',total,fmt(individualmean),fmt(setmean)])
    doc.table(['Problem','Cases',f'Skill {alpha[single]} alone',f'Set of {len(final)}'],rows,[180,67,130,R-L-377],True,29)
    if uncovered or rescued:
        doc.para('A family mean is n/a if any case lacks a valid score for that method. The counts in the map show how many test cases the set covered.',10.6)
    doc.para('Gap (差距) compares a result with a simple reference rule on the same problem. Lower is better. A gap of zero matches the reference. A negative gap means a shorter route or fewer bins.')
    doc.para('参考规则：路线题用“去最近可行地点”，装箱题把物品放进装完后剩余空间最小的可用箱子。总分给三类题相同的权重。',10.8,ACCENT)
    original=sm.get('initial_test_mean_gap')
    if original is not None and setmean is not None:
        delta=original-setmean
        if abs(delta)<.005:
            statement='The two means matched when rounded to two decimal places.'
        else:
            change='lower' if delta>0 else 'higher'
            statement=f'The final gap was {abs(delta):.2f} percentage points {change}.'
        doc.para(f'Before evolution, the starting set of {len(final)} scored {fmt(original)} on these same tests. {statement}',11.4,INK,'Bold')
    doc.h2('How much did the others contribute?')
    doc.para(f'{len(wins)} of the {len(final)} skills won at least one case outright (独自获胜). On {ties} cases, two or more skills tied for best (并列第一). {uncovered} cases had no eligible score.')
    doc.para(f"Against the three skills chosen together before testing, the ten won {comparison['ten_strict_wins']} cases outright and tied on {comparison['ties']}. Page 7 compares both three-skill choices.",11.4,INK,'Bold')
    doc.para('这次比较能说明同一组内的技能是否互补。要回答 Skill-S 是否优于 SkillOpt，还需在相同预算下比较这两种方法。',11,ACCENT)

    doc.start('How each skill was scored','每份技能为什么要独立评估三次？')
    counts={name:length_detail(cfg,name+'_counts') for name in ('design','selection','test')}
    doc.table(['Problem','Design 练习','Selection 选拔','Test 新题'],[[NAMES[f],*(v[i] for v in counts.values())] for i,f in enumerate(FAMILIES)],
              [155,112,142,R-L-409],height=27)
    proposals=cfg['population']*(cfg['generations']+1)
    design_count=proposals*cfg['repeats']*len(FAMILIES)*cfg['inner_budget']
    doc.para(f'The run evaluated {proposals} skill proposals and {design_count:,} code attempts. Each problem used sizes '+ ' and '.join(map(str,cfg['sizes'])) + '. The model was '+cfg['model']+'.',10.6,MUTED)
    doc.h2('1. Write the code  根据技能写代码')
    doc.para(f'The inner loop (内层循环) gave the agent one written skill and one problem type. It allowed {cfg["inner_budget"]} code attempts per independent design. The design cases scored the code and helped choose which version to keep.')
    doc.h2('2. Average three designs  先平均')
    doc.para('For each skill and problem type, the agent started three independent designs under the same written advice. On each instance, we averaged the gaps of those three designs. All three designs must give a valid result on that case for the skill to receive a score.')
    doc.para('例如在同一道题上，三次生成的规则得分为 2%、4%、6%，这份技能就得 4%。这是示例，用来解释计算顺序。',11,ACCENT)
    doc.h2('3. Compare skills  再比较')
    doc.para('On each instance, the set takes the lowest skill average. We average these best scores within each family and give the three families equal weight. The score assumes that every skill can be tried on each test case (逐题取最好成绩).')
    doc.para('Three designs help measure variation in the code produced under one skill. All three belong to the same search for a skill set. Repeating the entire search would measure variation across sets.')
    doc.para('这里的“三次”发生在每份技能内部。这次只运行了一次完整的外层搜索。',11,ACCENT)

    doc.start('What changed during search?', '外层每一轮都保留一整组技能')
    doc.para(f'The initial population already contained {len(final)} skills. In each later round the outer loop compared the previous group with proposed skills. It kept a set by first picking the strongest individual and then adding skills that helped on cases the set still handled poorly.')
    rows=[]
    previous=None
    for h in history:
        selected=h['survivors']
        added=len(set(selected)-set(previous)) if previous is not None else 0
        group=h['generation']
        rows.append(['Start 初始' if group==0 else f'Round {group}',len(selected),'initial set' if previous is None else str(added),fmt(h['mean_gap'])])
        previous=selected
    doc.table(['Stage','Kept 留下','New to set 新入选','Selection gap 选拔差距'],rows,
              [102,100,145,R-L-347],height=26)
    doc.para('A lower selection gap means the retained group covered the selection cases better. These cases stayed available during search. Only the final test scores show performance on new cases.')
    initial = sm.get('initial_test_mean_gap')
    if initial is not None:
        doc.h2('Starting set and final set on new tests')
        doc.para(f'The starting set averaged {fmt(initial)} and the final set averaged {fmt(setmean)} on the same new problems. The gap before and after search differed by {diff(initial,setmean)} percentage points (百分点，初始减最终).')
    doc.h2('A worked test case  看一道真实的题')
    examples=[(old-new,f,j,old,new,winners_) for f in FAMILIES
              for j,((new,winners_),old) in enumerate(zip(per_family[f],gaps[single][f],strict=True))
              if old is not None and new is not None and old-new>TOL]
    if examples:
        delta,f,j,old,new,which=max(examples,key=lambda item:item[0])
        win_names=', '.join(alpha[k] for k in which)
        doc.para(f'The largest measured gain over skill {alpha[single]} came on {LABELS[f]} case {j+1}. Its gap was {fmt(old)}. The lowest gap from the whole set was {fmt(new)}, achieved by {win_names}. The difference was {delta:.2f} percentage points.')
    else:
        doc.para(f'Among cases where both scores were available, the set tied the chosen individual on each case. The map shows all the ties.')
    variation=sm.get('repeat_variability_text') or describe_repeat_spread(rundir,final,cfg.get('repeats',3))
    if variation:
        doc.h2('How much did the three designs vary?')
        doc.para(variation)
    doc.para('同一份技能可能生成不同的代码。上面的测试结果先平均三次，再比较哪份技能在这道题上更强。',10.8,ACCENT)

    doc.start('Who won each test?', '每个格子代表一道题，字母表示该题唯一胜出的技能')
    doc.para('Cases run left to right in the saved dataset order. Each row starts with the case number. An equals sign marks a tie (并列), and an x marks a case with no eligible score. Letters label the final skills listed below.',10.5,gap=10)
    cols=20 if max(sizes.values())<=200 else 32
    cell_w=(R-L-42)/cols
    blocks=sum(math.ceil(s/cols) for s in sizes.values())
    cell_h=min(19,250/max(blocks,1))
    if cell_h<7: raise ValueError('Too many cases for this one-page map')
    for f in FAMILIES:
        doc.para(f'{NAMES[f]}   /   {sizes[f]}',11.5,INK,'Bold',4)
        for first in range(0,sizes[f],cols):
            doc.text(L,doc.y+cell_h*.64,str(first+1),min(9,cell_h*.64),'Text',MUTED)
            for ii,(_,ids) in enumerate(per_family[f][first:first+cols]):
                key=ids[0] if len(ids)==1 else None
                letter=alpha[key] if key is not None else ('=' if ids else 'x')
                color=SWATCH[final.index(key)%len(SWATCH)] if key is not None else ('#E4E8E9' if ids else '#DCB7AE')
                x=L+42+ii*cell_w
                doc.rect(x,doc.y-1,cell_w-1,cell_h-1,color)
                fs=min(9,cell_h*.60)
                doc.text(x+(cell_w-pdfmetrics.stringWidth(letter,'Bold',fs))/2,doc.y+cell_h*.65,
                         letter,fs,'Bold')
            doc.y+=cell_h
        doc.y+=9
    doc.h2('Reading the letters  字母对应哪份技能')
    total_sole=sum(wins.values())
    assert total_sole+ties+uncovered==total
    # Two short columns show all ten members when the grid uses multiple lines.
    for i,k in enumerate(final):
        col=i%2;row=i//2
        x=L+col*(R-L)/2;y=doc.y+row*19
        doc.rect(x,y-10,15,14,SWATCH[i%len(SWATCH)])
        doc.text(x+3,y+1,alpha[k],9,'Bold');doc.text(x+21,y+1,k,10.4)
        doc.text(x+113,y+1,f'{wins[k]} sole wins',9.5,'Text',MUTED)
    doc.y+=((len(final)+1)//2)*19+10
    doc.para('A skill can share the best result on many cases and still record few sole wins (独自获胜次数). All tied skills have the same score on that case.',10.7)
    doc.fit()

    doc.start('How large was EoH-S?', '对照文献采用了多少训练题和测试题？')
    doc.para('EoH-S trained a separate set of 10 heuristics for each problem family. The counts below refer to the synthetic experiments reported in Tables 1 and 2.',12)
    doc.table(['Problem','Training 训练','Test in main tables 测试'],[
        ['TSP',128,'64  (4 sizes x 16)'],['CVRP',256,'128  (4 sizes x 32)'],
        ['Online bin packing',128,'30  (6 settings x 5)']
    ],[176,125,R-L-301],height=29)
    doc.para('The TSP generator and Appendix B also include 16 instances with 1,000 cities. This gives 80 generated TSP test instances. Main Table 2 shows the four sizes from 50 to 500 cities, totaling 64.')
    doc.para('TSP 的两个数字指不同范围：主表用了 4 种规模，共 64 道题；附录多算了 1,000 个城市那组，一共 80 道题。',10.8,ACCENT)
    doc.h2('How to compare the two studies')
    doc.para('EoH-S averaged three independent runs of the entire search. In Skill-S, each skill has three independent code designs per family. The level where a repeat happens matters when interpreting stability (稳定性).')
    doc.para('EoH-S measured routing gaps against LKH and packing gaps against a lower bound. This Skill-S experiment measures each gap against a simple reference solver. Their published gap values use different reference costs.')
    doc.para('EoH-S 每类题单独找十个启发式规则。Skill-S 在三类题上共同找十份技能，由每份技能指导生成规则。',10.8,ACCENT)
    doc.h2('Sources  资料来源')
    doc.link('Liu et al. / Published EoH-S paper, Tables 1 and 2',
             'https://ojs.aaai.org/index.php/AAAI/article/download/41038/44999')
    doc.link('Authors\' appendix / Data generation for each problem family',
             'https://arxiv.org/html/2508.03082v1#A2')
    doc.link('Authors\' repository / TSP test instance generator',
             'https://github.com/FeiLiu36/EoH-S/blob/main/datasets/tsp/get_instance_testing.py')
    doc.start('The final skill set','最终留下了哪十份技能？')
    doc.para('Each entry quotes the start of a retained design principle (设计原则). The final-artifacts ZIP holds the complete skill text and the frozen programs. Letters match the winner map.',10.7)
    for k in final:
        member=read_json(rundir/'skills'/k/'member.json')['member']
        match=re.search(r'^## Design principle\s*$(.*?)(?=^## |\Z)',member['skill'],re.M|re.S)
        if not match:
            raise ValueError('Missing design principle in '+k)
        passage=' '.join(re.sub(r'[*`#]','',match.group(1)).split())
        # Two physical lines per excerpt; leave all complete text in the companion archive.
        cutoff=185
        prefix=passage[:cutoff]
        if len(passage)>len(prefix):
            prefix=prefix.rsplit(' ',1)[0]+'…'
        tokens=prefix.split()
        while tokens:
            probe=' '.join(tokens)
            widths=[sum(width for _,_,width in doc.words(word,'Text',10.4)) for word in tokens]
            space=pdfmetrics.stringWidth(' ','Text',10.4)
            nlines=1; linew=0
            for wordw in widths:
                if linew and linew+space+wordw>R-L:
                    nlines+=1
                    linew=0
                linew+=wordw+(space if linew else 0)
            if nlines<=2 and max(widths)<=R-L:
                prefix=probe.rstrip('…')+('…' if len(probe)<len(passage) else '')
                break
            tokens.pop()
        if not tokens:
            prefix=passage[:55]+'…'
        source_id='skill-'+k
        doc.pdf.bookmarkHorizontalAbsolute(source_id,H-doc.y+12)
        doc.pdf.addOutlineEntry(alpha[k]+'  '+k,source_id,level=1)
        doc.para(alpha[k]+'   '+k+'   /   '+member['operator'],10.4,ACCENT,'Bold',0)
        doc.para(prefix,10.4,gap=5)
    doc.start('Would three skills be enough?', '只用三份技能够不够？')
    by_family=controls['assigned_by_family']
    tags=', '.join(f'{LABELS[f]} = {alpha[by_family[f]]}' for f in FAMILIES)
    group=', '.join(alpha[k] for k in controls['joint_three'])
    doc.h2('One skill per family  每种题型固定一份技能')
    doc.para(f'On the selection cases, we picked the strongest skill for each problem family. On a new case, its problem type chose the skill: {tags}. The same skill could serve multiple families.',11.1)
    doc.h2('Three chosen as a set  一起选三份')
    doc.para(f'We checked all {controls["triples_considered"]} three-skill subsets on the selection cases. We kept {group}. On each test case, those three each get a try and we keep their best score. Both smaller controls use the same final pool and the same averaged designs.',11.1)
    doc.para('两种方案都先用选拔题确定。固定方案每题只用一份；三人组方案每题取三份中的最好成绩。它们都来自本次训练好的十份技能。',10.5,ACCENT)
    groups=('one_per_family','joint_three','ten')
    rows=[[NAMES[f] if f!='all' else 'All pooled 全部', *[fmt(controlscores[m][f]['mean_gap']) for m in groups]]
          for f in [*FAMILIES,'all']]
    doc.table(['Test gaps','Assigned 固定一份','Best three 三份','All ten 十份'],rows,[135,138,119,R-L-392],True,23)
    wins_vs=diagnostic['ten_vs']
    outcome=[]
    for tag,title in [('one_per_family','vs. assigned 固定'),('joint_three','vs. three 三份')]:
        x=wins_vs[tag]['all']
        gain=x['mean_gain_pp_on_paired_cases']
        outcome.append([title,x['ten_strict_wins'],x['ties'],x['only_ten_valid'],x['both_missing'],
                        'n/a' if gain is None else f'{gain:.2f}'])
    doc.table(['All tests','10 wins','Ties','Only 10 valid','Neither valid','Gain (pp)'],outcome,
              [122,65,48,89,89,R-L-413],height=23)
    doc.para('Gain = the average reduction in gap, in percentage points, on cases where both options scored. A skill is eligible on a case only if all three code designs scored. A full mean is n/a when any case is uncovered.',10.2)
    doc.para('Because the ten include the three, taking the best of all ten always matches or improves the best of three. The size and frequency of improvement tell us what the seven extra skills contributed. Separately training three specialists would answer a different question.',10.5)
    doc.para('十份中包含那三份，所以逐题取最好成绩时，十份天然占优。要看的是多出来的七份到底赢了多少题，以及差距缩小了多少。',10.6,ACCENT)
    doc.finish()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_dir',type=Path)
    parser.add_argument('pdf',type=Path)
    args=parser.parse_args()
    build(args.run_dir.resolve(),args.pdf.resolve())
