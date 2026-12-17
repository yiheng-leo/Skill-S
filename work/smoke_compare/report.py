"""Create the PDF, two requested figures, and audit tables after both methods have finished."""
import argparse
import importlib.util
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
from report_scores import GROUPS, METHODS, NAMES, NCASES, export_records, read, score, subtract

from report_audit import audit_winners
from report_appendix import append
from report_resources import resource_record
from report_layout import Pages as BasePages, register_fonts, INK, ACCENT, H, L, R

PY_PLOT=sys.executable if importlib.util.find_spec('matplotlib') else '/Library/Frameworks/Python.framework/Versions/3.10/bin/python3'


def fmt(n, suffix='%', sign=True):
    if n is None: return 'n/a'
    if abs(n)<.005:n=0.
    return (f'{n:+.2f}' if sign and n!=0 else f'{n:.2f}')+suffix


def quality_text(skill, algo):
    if skill is None or algo is None: return 'An overall ranking requires full test coverage by both methods.'
    delta = algo-skill
    if abs(delta)<1e-8: return 'The two methods have the same mean gap over the three problem families.'
    winner = METHODS[0] if delta>0 else METHODS[1]
    return f'{winner} has the lower three-problem mean by {abs(delta):.2f} percentage points.'


class Pages(BasePages):
    def __init__(self,path,run):
        super().__init__(path,run)
        self.pdf.setTitle('Smoke-compare | Skill-S and AlgoEvo')
        self.pdf.setAuthor('Skill-S experimental record')

    def figure(self,png):
        from PIL import Image
        with Image.open(png) as im:
            h=(R-L)*im.height/im.width
        top=self.y-7
        self.pdf.drawImage(str(png), L,H-top-h,width=R-L,height=h,mask='auto')
        self.y=top+h+19
        self.fit()


def make_pdf(scored, out, outpdf, resources, audit):
    register_fonts()
    ids=scored['run_ids']; n=len(ids)
    doc=Pages(outpdf,'smoke-compare' + (f'  /  partial: {n} of 3 searches' if scored['partial'] else ''))
    agg=scored['aggregate']; meta=scored.get('metadata',{})
    s,a=METHODS
    score_s,score_a=(agg[m]['three_problem_mean'] for m in METHODS)
    doc.start('Skill-S and AlgoEvo','十份互补技能与十次独立搜索，哪种在新题上表现更好？')
    if scored['partial']:
        doc.para(f'Interim result / 阶段性结果. {n} of 3 planned pairs have complete held-out records.',
                 font='Bold',color=ACCENT)
    doc.para(quality_text(score_s,score_a),16,INK,'Bold')
    doc.para('Each method can try 10 candidates on each case. Gap is 100 × (candidate cost / reference cost − 1). '
             'A negative gap means a shorter route or fewer bins than the shared reference on that case.')
    doc.table(['Test condition','Cases','Skill-S','AlgoEvo','Gain (pp)'],
              [[name,NCASES,fmt(agg[s]['groups'][g]),fmt(agg[a]['groups'][g]),
                fmt(subtract(agg[a]['groups'][g],agg[s]['groups'][g]),'')] for g,name in zip(GROUPS,NAMES,strict=True)]+
              [['Equal-weight problems',320,fmt(score_s),fmt(score_a),fmt(subtract(score_a,score_s),'')]],
              [153,53,91,91,R-L-388],boldlast=True,height=28)
    doc.para('Gain = AlgoEvo gap minus Skill-S gap. A positive value favors Skill-S. '
             'TSP and CVRP each have 128 cases; packing has 64. The last row gives each problem one-third weight.',10.8)
    doc.para('“差距”越小越好。若差距为 −2%，表示路线比参考方法短 2%，或平均箱数少 2%。'
             '最后一行给三类问题相同权重。',11,ACCENT)
    doc.h2('What happened on the transfer task?')
    bp=[agg[m]['groups']['bp_transfer'] for m in METHODS]
    if None in bp:
        doc.para('At least one packing test case had an uncovered repeat or search. See the coverage counts on page 2.')
    elif abs(bp[0]-bp[1])<1e-8:
        doc.para('Both methods returned the same average gap on the new online packing task.')
    else:
        pwin=s if bp[0]<bp[1] else a
        doc.para(f'{pwin} had the lower packing gap by {abs(bp[0]-bp[1]):.2f} points. Both methods first saw '
                 'the packing task and its 16 practice cases after their training knowledge had been frozen.')
    doc.para('原来的训练题是路线题。转移到装箱时，两种方法各自得到同样的练习机会，再测 64 道新题。',11,ACCENT)

    doc.start('Scores across instances','全部 320 道测试题的得分')
    doc.figure(out/'smoke-compare-instances.png')
    doc.para('Within each search we average three independent designs for each candidate on a case and '
             'take the lowest average among its ten candidates. The plotted point then averages the '
             f'{n} search-level results for that same case.')
    counts={label:sum(u.get(label,0) for u in scored['comparisons'].values()) for label in
            [s,a,'Tie','Skill-S only valid','AlgoEvo only valid','Neither scored']}
    doc.table(['Among the 320 paired cases','Count','Among the 320 paired cases','Count'],[
        ['Skill-S lower',counts[s],'Only Skill-S scored',counts['Skill-S only valid']],
        ['AlgoEvo lower',counts[a],'Only AlgoEvo scored',counts['AlgoEvo only valid']],
        ['Equal to numerical precision',counts['Tie'],'Neither scored',counts['Neither scored']]],
        [190,49,190,R-L-429],height=24)
    doc.para('A candidate needs all three designs to give a valid score on the instance. If all ten '
             'candidates fail that rule, the method has no score there. We display a missing mean '
             'whenever one of its required cases or searches is missing.',10.5)
    doc.para('同一道题允许不同技能获胜。连线只表示题目排列顺序。“并列”是指在数值精度范围内两种方法得分相同。',11,ACCENT)

    doc.start('Average score by problem','三类问题平均分，以及“更平”的含义')
    doc.figure(out/'smoke-compare-problems.png')
    doc.table(['Profile on new cases','Skill-S','AlgoEvo'],[
        ['Range of three problem means (pp)',*(fmt(agg[m]['problem_range'],'',False) for m in METHODS)],
        ['SD across 320 plotted scores (pp)',*(fmt(agg[m]['case_sd'],'',False) for m in METHODS)],
        ['Mean across all 320 instances',*(fmt(agg[m]['unweighted_case_mean']) for m in METHODS)],
        ['Equal-weight mean over three problems',fmt(score_s),fmt(score_a)]],[268,105,R-L-373],height=24)
    flat=[agg[m]['problem_range'] for m in METHODS]
    if None in flat:
        doc.para('The family spread requires complete scores for all three families.')
    elif abs(flat[0]-flat[1])<1e-8:
        doc.para('The two profiles have the same range across their three problem means.')
    else:
        method=s if flat[0]<flat[1] else a
        doc.para(f'{method} has the flatter family profile by this definition. Range is highest family mean '
                 'minus lowest. The standard deviation (SD) describes spread across individual test scores.')
    doc.para('The reference policy also changes between problems. Its strength can affect the spread of percentage gaps.',10.7)
    doc.para('“平”指三类问题的分数接近。参照方法的强弱会影响波动，因此还要看平均差距和每类问题的结果。',11,ACCENT)

    doc.start('How the comparison worked','训练、冻结与公平比较')
    doc.h2('Train on two tasks')
    doc.para('The source tasks are constructive TSP and CVRP. Each has 16 design cases and 32 '
             'selection cases, with sizes 20 and 50. Skill-S starts with 10 skills, proposes 10 per round '
             'for 3 rounds using complementary and local search, and greedily retains 10. Each '
             'skill guides three independent searches of three drafts for each source task.')
    doc.para('AlgoEvo uses ten independent histories. Each trains on both tasks, with a ceiling of '
             '36 scored attempts per history and source task. Each method has a planned ceiling of '
             '720 scored source-training attempts per complete search.')
    doc.para('The TSP shift changes uniformly located cities to clusters. The CVRP shift reduces truck capacity '
             'from 40 to 25. The references choose the nearest city for TSP, the nearest feasible customer '
             'for CVRP and the tightest fitting bin for online packing.')
    doc.h2('Freeze knowledge and design fresh programs')
    doc.para('Each frozen slot and task receives 3 independent readouts of at most 3 scored candidate '
             'attempts each. Each replica keeps its best valid practice design. The same frozen routing '
             'code is applied to familiar and shifted routing tests. Packing is introduced after source training.')
    doc.h2('Compare the paired searches')
    rows=[[str(idx+1),*(fmt(scored['per_run'][rid][m]['three_problem_mean']) for m in METHODS),
           *(f"{scored['per_run'][rid][m]['set_cases_valid']}/320" for m in METHODS)] for idx,rid in enumerate(ids)]
    doc.table(['Search','Skill-S','AlgoEvo','S-S coverage','AE coverage'],rows,[80,90,90,100,R-L-360],height=26)
    doc.para('Each run uses its own final knowledge. Every run and method uses the same held-out '
             'cases. Across-run spread describes these observed repetitions. The comparison tests '
             'best-of-ten performance when all ten candidates can be tried. AlgoEvo can use a different '
             'history for each instance, including across TSP and CVRP.',10.7)
    doc.para('每道题先平均同一候选的三次结果，再在十个候选中取最好值。每次完整训练分别计算，不能从不同训练中挑最好的结果。',11,ACCENT)

    append(doc, scored, resources, audit)
    doc.finish()


def publish(rundir, out, partial, *, payload=None):
    if payload is None: payload=read(rundir/'report_input.json')
    scored=score(payload,partial=partial)
    resources=resource_record(rundir,scored['run_ids'])
    audit=audit_winners(scored,rundir)
    out.mkdir(parents=True,exist_ok=True)
    # Only move finished outputs into place after the graph and PDF checks complete.
    with tempfile.TemporaryDirectory(dir=out,prefix='.compare-report-') as td:
        tmp=Path(td);export_records(scored,tmp)
        for label,record in [('winning-source-audit',audit),('resources',resources)]:
            (tmp/f'smoke-compare-{label}.json').write_text(json.dumps(record,indent=2,allow_nan=False)+'\n')
        plot_python=os.environ.get('SMOKE_COMPARE_PLOT_PYTHON',PY_PLOT)
        subprocess.run([plot_python,Path(__file__).with_name('report_figures.py'),
                        tmp/'smoke-compare-metrics.json',tmp],check=True)
        name='smoke-compare-report.pdf'
        make_pdf(scored,tmp,tmp/name,resources,audit)
        from pypdf import PdfReader
        pdf=PdfReader(tmp/name)
        if len(pdf.pages)<4 or 'Skill-S' not in pdf.pages[0].extract_text():
            raise ValueError('Final PDF missing summary.')
        if '装箱' not in ''.join(p.extract_text() for p in pdf.pages):
            raise ValueError('Chinese report text missing.')
        prefix=f'interim-{len(scored["run_ids"])}-of-3-' if partial else ''
        for p in sorted(tmp.iterdir(),key=lambda path:path.name==name):
            os.replace(p,out/(prefix+p.name))
    print('Published',out/(prefix+name),flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('run_dir',type=Path)
    cli.add_argument('--out',type=Path)
    cli.add_argument('--partial',action='store_true',help='Explicitly mark results from fewer than 3 fully paired searches.')
    args=cli.parse_args()
    publish(args.run_dir,args.out or args.run_dir,args.partial)
