"""Render the paired experience-card study after all independent runs are complete."""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'smoke_compare'))
from report_scores import GROUPS, PROBLEMS, portfolio, run_stats, mean

BASE = 'Skill-S'
ARM = 'Skill-S + cards'
RUNS = ['repeat-1', 'repeat-2', 'repeat-3']
METHODS = [BASE, ARM, 'AlgoEvo', 'SkillOpt']
LABELS = ['TSP familiar', 'TSP clustered', 'CVRP familiar', 'CVRP tight', 'Packing transfer']
TEAL, GRAY, DARK, ORANGE = '#006e68', '#516986', '#193444', '#af5117'


def read(path):
    return json.loads(Path(path).read_bytes())


def diff(a, b):
    return None if a is None or b is None else a - b


def fmt(x, places=2, unit='%'):
    if x is None:
        return 'n/a'
    return f'{0 if abs(x) < 0.5*10**-places else x:.{places}f}{unit}'


def wrt(a, b):
    if a is None or b is None:
        return 'unscored'
    if math.isclose(a, b, abs_tol=1e-8, rel_tol=0):
        return 'tied'
    return 'better' if a < b else 'worse'


def matched_data(root, ids):
    """Reconstruct all portfolio scores for only the requested matched repetitions."""
    spec = read(root/'protocol.json')
    resources, per_run = {}, {}
    allscores = {m:[] for m in METHODS}
    budgets = {m:{'train':Counter(),'readout':Counter()} for m in (BASE,'AlgoEvo','SkillOpt')}
    for rid in ids:
        resources[rid] = read(root/rid/'complete.json')
        budget = spec['archived_actual_budgets']['by_repeat'][rid]
        for m, phases in budgets.items():
            for stage,counts in phases.items():
                counts.update(budget[m][stage])
        prior = read(root.parent/'smoke-compare'/rid/'paired-results.json')['methods']
        raw = {**prior, ARM:read(root/rid/'test/test-scores.json')['gaps'],
               'SkillOpt':read(root.parent/'skillopt-compare'/rid/'test/test-scores.json')['gaps']}
        per_run[rid] = {}
        for m in METHODS:
            scores = {g:portfolio(raw[m][g])[0] for g in GROUPS}
            allscores[m].append(scores)
            per_run[rid][m]=run_stats(scores)
    cases = {m:{g:[mean(values) for values in zip(*(run[g] for run in allscores[m]),strict=True)]
                for g in GROUPS} for m in METHODS}
    return dict(run_ids=ids, cases=cases, per_run=per_run, aggregate={m:run_stats(c) for m,c in cases.items()},
                resources_new_arm=resources, archived_actual_budgets={'totals':budgets},methods=METHODS)


def verify(root, data):
    """Validate complete official outputs by rebuilding from the raw three-search scores."""
    protocol = read(root/'protocol.json')
    if data['run_ids'] != RUNS or set(data['methods']) != set(METHODS):
        raise ValueError('Expected four methods and three complete paired repetitions.')
    if not protocol['experience_cards'] or protocol['cards_per_source_skill'] != 6:
        raise ValueError('Expected the six-card treatment.')
    checked=matched_data(root,RUNS)
    for name in ('resources_new_arm','per_run','cases','aggregate'):
        if checked[name] != data[name]:
            raise ValueError(f'Reconstructed {name} differ from the official comparison.')
    return protocol


def figures(data, out):
    from report_figures import array, np, plt
    run_text=', '.join(r.split('-')[-1] for r in data['run_ids'])
    if data.get('exception_sensitivity'): run_text += ' (run 2 uses a wording exception)'
    fig, (gap, delta) = plt.subplots(2, 1, figsize=(12.8, 6.8), sharex=True,
                                    gridspec_kw={'height_ratios':[1.9, 1]})
    fig.subplots_adjust(left=.08, right=.973, bottom=.14, top=.74, hspace=.14)
    fig.text(.08,.934,'Performance on each of the 320 held-out cases',fontsize=19,weight='bold',color=DARK)
    fig.text(.08,.88,f'Each point averages matched runs {run_text}. Lower cost gives a lower gap.',fontsize=11,color=DARK)
    for ax in (gap,delta):
        ax.set_axisbelow(True)
        ax.grid(axis='y',color='#dce6e7',linewidth=.7)
        ax.tick_params(axis='both',length=0)
        ax.axhline(0,color='#7b8b91',linewidth=.8)
    for n,g in enumerate(GROUPS):
        x = np.arange(1+n*64,65+n*64)
        for ax in (gap,delta):
            if n%2: ax.axvspan(x[0]-.5,x[-1]+.5,color='#f3f6f8',zorder=0)
            if n: ax.axvline(x[0]-.5,color='#b9c7c9',linewidth=.7)
        gap.text(np.mean(x),1.025,LABELS[n],ha='center',transform=gap.get_xaxis_transform(),fontsize=10)
        old, new = [array(data['cases'][m][g]) for m in (BASE,ARM)]
        for values, label, style, color in [(old,'Original Skill-S','--',GRAY),(new,'Skill-S + cards','-',TEAL)]:
            gap.plot(x,values,style,color=color,alpha=.93,linewidth=1.25,marker='.',ms=2.9,
                     label=label if n==0 else None)
        differences = new-old
        delta.vlines(x,0,differences,color=np.where(differences>0,ORANGE,TEAL),linewidth=1.6)
    gap.legend(loc='lower left',bbox_to_anchor=(0,1.11),frameon=False,ncol=2,borderaxespad=0)
    gap.set_ylabel('Gap to reference (%)');delta.set_ylabel('Cards − original (pp)')
    delta.set_xlim(.5,320.5);delta.set_xticks([1,32,64,96,128,160,192,224,256,288,320])
    delta.set_xlabel('Test instance in saved order',labelpad=7)
    fig.text(.08,.036,'In the lower panel, bars below zero favor cards. Each shaded band is one 64-case condition.',fontsize=10,color=DARK)
    fig.savefig(out/'by-instance.png',dpi=200,facecolor='white');plt.close(fig)

    fig, ax = plt.subplots(figsize=(10.6,5.2))
    fig.subplots_adjust(left=.1,right=.95,bottom=.22,top=.68)
    fig.text(.08,.93,'Average score by problem',fontsize=19,weight='bold',color=DARK)
    fig.text(.08,.86,f'Large points show the mean over runs {run_text}. Small points show each individual run.',fontsize=11,color=DARK)
    xs=np.arange(3)
    ax.set_axisbelow(True);ax.grid(axis='y',color='#dce6e7',linewidth=.8)
    ax.axhline(0,color='#7b8b91',linewidth=.8);ax.set_ylabel('Gap to reference (%)')
    for k,(m,c,lin,marker) in enumerate([(BASE,GRAY,'--','s'),(ARM,TEAL,'-','o')]):
        vals=[data['aggregate'][m]['problems'][p] for p in PROBLEMS]
        ax.plot(xs, array(vals),lin,color=c,marker=marker,linewidth=2.3,ms=8,label=m)
        for j,r in enumerate(data['run_ids']):
            vec=[data['per_run'][r][m]['problems'][p] for p in PROBLEMS]
            ax.scatter(xs+(k-.5)*.12+(j-1)*.021, array(vec), color=c,alpha=.48,s=18,marker=marker)
    ax.set_xticks(xs,list(PROBLEMS));ax.set_xlim(-.35,2.35)
    ax.tick_params(axis='both',length=0)
    ax.legend(loc='lower left',bbox_to_anchor=(0,1.02),ncol=2,frameon=False,borderaxespad=0)
    fig.text(.08,.073,'Routing scores average familiar and shifted cases. Packing was introduced after skills were frozen.',fontsize=10,color=DARK)
    fig.savefig(out/'by-problem.png',dpi=200,facecolor='white');plt.close(fig)


def budget(data):
    archived=data['archived_actual_budgets']['totals']
    cols=['calls','input_tokens','output_tokens']
    totals={m:Counter({k:sum(s[k] for s in archived[m].values()) for k in cols})
            for m in (BASE, 'AlgoEvo','SkillOpt')}
    new,shared=Counter(),Counter()
    for done in data['resources_new_arm'].values():
        for usage in (done['actual_train_usage'],done['actual_readout_usage']):
            new.update({k:usage[k] for k in cols})
        shared.update({k:done['reused_initial_usage'][k] for k in cols})
    return totals,new,shared


def all_method_usage(data):
    prior,new,reused=budget(data)
    return [(m, 'With cards' if m==ARM else m, new+reused if m==ARM else prior[m]) for m in METHODS]


def pdf(data,spec,out):
    from report import Pages, register_fonts, ACCENT, INK, R, L
    agg=data['aggregate'];runs=data['per_run'];width=R-L
    ids=data['run_ids']
    doc=Pages(out/'report.pdf',f'Skill-S   /   Paired experience-card comparison   /   {len(ids)} matched repetitions')
    doc.pdf.setTitle('Skill-S with and without experience cards')
    old = agg[BASE]['three_problem_mean']; new = agg[ARM]['three_problem_mean']; d=diff(new,old)
    rel = wrt(new,old)
    headline = {'better':'improved', 'worse':'worsened', 'tied':'matched','unscored':'left incomplete'}[rel]
    doc.start('Did experience cards help?', '同一实验设置下，经验卡是否提高了表现？')
    if rel in ('better','worse'):
        doc.para(f'Adding cards {headline} the three-problem mean by {abs(d):.2f} percentage points.',16,INK,'Bold')
    else:
        doc.para(f'Adding cards {headline} the baseline three-problem mean.',16,INK,'Bold')
    if data.get('exception_note'):
        doc.para('Identical-rule comparison uses repetitions 1 and 3 only. '+data['exception_note'],11,ACCENT,'Bold')
    if data.get('sensitivity'):
        x=data['sensitivity']['aggregate']
        doc.para(f"Including the wording exception in repetition 2, the all-three means were "
                 f"{fmt(x[BASE]['three_problem_mean'])} for original Skill-S and {fmt(x[ARM]['three_problem_mean'])} "
                 "with cards. Page 5 shows the details.",11)
    doc.para('Each score is a percentage gap to the same simple reference for that problem. A lower score means a shorter route or fewer bins.')
    rows=[]
    for name in PROBLEMS:
        rows.append([name,*[fmt(agg[m]['problems'][name],3) for m in METHODS]])
    rows.append(['Equal-weight mean',*[fmt(agg[m]['three_problem_mean'],3) for m in METHODS]])
    doc.table(['Test problem','Skill-S','With cards','AlgoEvo','SkillOpt'],rows,[130,94,99,97,width-420],boldlast=True)
    doc.h2('Did the change repeat?')
    doc.table(['Training run','Original Skill-S','With cards','Cards minus original'],
              [[r.split('-')[-1],fmt(runs[r][BASE]['three_problem_mean']),fmt(runs[r][ARM]['three_problem_mean']),
                fmt(diff(runs[r][ARM]['three_problem_mean'],runs[r][BASE]['three_problem_mean']),2,' pp')]
               for r in ids],[92,118,110,width-320])
    doc.para('Each row pairs two populations that started with the same ten documents and the same initial heuristic scores. The outer-loop prompts then diverged. Subsequent model responses were sampled independently.')
    if data.get('failure_detail'):
        doc.para(data['failure_detail'],10.5)
    doc.para('三类问题各占总平均的三分之一。两种版本使用同一组初始技能、实例和评估预算。',11,ACCENT)

    doc.start('Which problems changed?', '分别比较旅行商、车辆路径和装箱问题')
    doc.figure(out/'by-problem.png')
    doc.table(['Test condition','Original Skill-S','With cards','Paired change'],
              [[name,fmt(agg[BASE]['groups'][g],3),fmt(agg[ARM]['groups'][g],3),
                fmt(diff(agg[ARM]['groups'][g],agg[BASE]['groups'][g]),3,' pp')]
               for name,g in zip(LABELS,GROUPS)],[145,126,105,width-376])
    doc.para('The flatter-line question uses the range from the lowest to the highest family score. '
             f'That range was {fmt(agg[BASE]["problem_range"],2," pp")} for original Skill-S and '
             f'{fmt(agg[ARM]["problem_range"],2," pp")} with cards. The family-specific reference affects both curves.')
    doc.para('差距越低越好。曲线更平表示三类问题之间的差距更接近。',11,ACCENT)

    doc.start('Where did the scores move?', '逐个测试实例比较两种方法')
    doc.figure(out/'by-instance.png')
    result=Counter(wrt(a,b) for g in GROUPS for a,b in zip(data['cases'][ARM][g],data['cases'][BASE][g],strict=True))
    doc.table(['With cards','Better','Tied','Worse','Unscored'],
              [['Cases',*[str(result[k]) for k in ('better','tied','worse','unscored')]]],
              [105,100,100,100,width-405])
    doc.para('The unit here is one complete test instance. Each skill guides three independent heuristic searches. On each test case, its slot score is the average of all three implementations. The set takes the lowest available slot score among ten slots.')
    doc.para('Each point then averages the same case across the included training repetitions. The winning slot can change from one instance to the next. These scores measure the coverage available when testing all ten slots.')
    doc.para('每个实例都可以由不同的技能胜出。先把一个技能的三次结果平均，再从十个技能中选该实例的最佳分数。',11,ACCENT)

    doc.start('What the experiment held fixed','固定的设置、卡片的来源与实际用量')
    doc.para('Each skill produced three TSP and three CVRP cards from the existing inner searches. Each card records three drafts on the same 16 design cases, their scores and available code-change evidence. Local search received one parent’s six cards. Complementary search received six cards from each of two parents.')
    doc.para(f'Both versions used {spec["archived_protocol"]["model"]}, 32 selection cases per routing problem, ten survivors and three updates after initialization. Each repetition allowed 720 source heuristic drafts and 270 fresh drafts across all three families. Packing entered only after freezing, with 16 practice cases before held-out scoring.')
    doc.h2(f'Recorded model usage across {len(ids)} matched repetitions')
    tot,fresh,reuse=budget(data)
    def row(k,v):
        return [k,f'{v["calls"]:,}',f'{v["input_tokens"]/1e6:.3f}M',f'{v["output_tokens"]/1e6:.3f}M']
    doc.table(['Method or phase','Calls','Input tokens','Output tokens'],
              [row(BASE,tot[BASE]),row('With cards, new work',fresh),row('Reused initial work',reuse),
               row('With cards, total work',fresh+reuse),row('AlgoEvo',tot['AlgoEvo']),row('SkillOpt',tot['SkillOpt'])],
              [180,85,120,width-385])
    doc.para('The card summaries required zero model calls. Each repetition reused 180 original generation-zero drafts and paid for 540 new source drafts plus 270 fresh drafts. Reused calls and tokens count toward the effective budget. These are usage records rather than billed currency.')
    if 'excluded_usage' in data:
        u=data['excluded_usage']
        doc.para(f'Repeat 2 used {u["calls"]:,} new calls and {u["tokens"]/1e6:.3f}M new tokens. '
                 'That spend is excluded from the matched table above.')
    doc.para('The 320 historical test instances and their original baseline scores were reused. Earlier results motivated this change, so the evidence is exploratory for this benchmark.')
    doc.para('卡片由已有训练记录直接生成。已用过同一测试集，结论适用于这次配对比较。',11,ACCENT)
    if 'sensitivity' in data:
        sm=data['sensitivity']
        doc.run='Skill-S   /   Sensitivity analysis   /   3 repetitions including the exception'
        doc.start('Sensitivity to the run exception','加入采用例外规则的第二次运行')
        doc.para(data['deviation'],13,INK,'Bold')
        doc.para('The primary analysis on page 1 compares the two repetitions completed under the identical protocol. The table here includes all three repetitions and uses the same repetitions for both methods.')
        rows=[]
        for problem in PROBLEMS:
            a=sm['aggregate'][BASE]['problems'][problem];b=sm['aggregate'][ARM]['problems'][problem]
            rows.append([problem,fmt(a,3),fmt(b,3), fmt(diff(b,a),3,' pp')])
        a=sm['aggregate'][BASE]['three_problem_mean'];b=sm['aggregate'][ARM]['three_problem_mean']
        rows.append(['Three-problem mean',fmt(a,3),fmt(b,3),fmt(diff(b,a),3,' pp')])
        doc.table(['Across three runs','Original Skill-S','With cards','Paired change'],rows,[144,125,110,width-379],boldlast=True)
        a=sm['per_run']['repeat-2'][BASE]['three_problem_mean'];b=sm['per_run']['repeat-2'][ARM]['three_problem_mean']
        doc.para(f'The second repetition scored {fmt(a,3)} with original Skill-S and {fmt(b,3)} with the cards version.')
        doc.h2('Context across all three repetitions')
        doc.table(['Method','Overall gap','Effective model calls','Total tokens'],
                  [[label,fmt(sm['aggregate'][m]['three_problem_mean'],3), f"{c['calls']:,}",
                    f"{(c['input_tokens']+c['output_tokens'])/1e6:.3f}M"]
                   for m,label,c in all_method_usage(sm)],
                  [122,105,158,width-385])
        base,new,shared=budget(sm)
        doc.para(f"The cards arm made {new['calls']:,} new requests and reused {shared['calls']:,} archived requests. "
                 "All five proposal attempts for the exceptional candidate are included.")
        doc.para('This sensitivity analysis includes the second repetition under the recorded wording exception. Future replications can specify the wording rule before starting.')
    doc.finish()


def publish(root, out, partial=False, deviation=None):
    if partial or deviation:
        spec=read(root/'protocol.json')
        data=matched_data(root,['repeat-1','repeat-3'])
        if partial:
            failed=read(root/'repeat-2/proposal-limit.json')
            if failed.get('status')!='failed_under_registered_rule' or failed.get('attempts')!=5:
                raise ValueError('The failure record differs from the registered five-attempt rule.')
            data['failure_detail']=('In repeat 2, the first proposal mentioned bin packing, and all four '
                                    'retries used “bin-feasibility” in CVRP guidance. The shared source-only '
                                    'filter rejected all five. The missing result could change the overall effect.')
        if partial and (root/'repeat-2/complete.json').exists():
            raise ValueError('Repeat 2 has a completion marker; specify its actual status.')
        data['exception_note']='With cards, two of three runs completed. Original Skill-S completed all three. Repeat 2 has no held-out score.' if partial else 'Repeat 2 required a rule exception. Its result is shown separately in the sensitivity analysis.'
        u=Counter()
        for line in (root/'usage.jsonl').read_text().splitlines():
            row=json.loads(line)
            if row['arm'].startswith('repeat-2/'):u.update(calls=1,tokens=row['input_tokens']+row['output_tokens'])
        data['excluded_usage']=dict(calls=u['calls'],tokens=u['tokens'])
        if deviation:
            approval=read(root/'repeat-2/accepted-source-proposal.json')
            if (approval['candidate']!='g002-s002' or approval['decision']!='accept_unchanged_first_saved_routing_only_retry'
                    or approval['requested_extra_model_calls']!=0 or approval['held_out_evaluations_before_decision']!=0):
                raise ValueError('Expected a documented routing-only retry decision.')
            official=read(root/'comparison.json')
            verify(root,official)
            data['sensitivity']=official
            data['deviation']=deviation
    else:
        data=read(root/'comparison.json')
        spec=verify(root,data)
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as temp:
        temp=Path(temp)
        (temp/'plot-data.json').write_text(json.dumps({k:data[k] for k in ('run_ids','cases','aggregate','per_run')},allow_nan=False))
        subprocess.run(['/Library/Frameworks/Python.framework/Versions/3.10/bin/python3',
                        str(Path(__file__).resolve()),str(temp/'plot-data.json'),'--figures',str(temp)],check=True)
        from report_layout import register_fonts
        register_fonts()
        pdf(data,spec,temp)
        files=['report.pdf','by-problem.png','by-instance.png']
        if data.get('sensitivity'):
            subset=data['sensitivity']
            view={k:subset[k] for k in ('run_ids','cases','aggregate','per_run')}
            view['exception_sensitivity']=True
            (temp/'sensitivity.json').write_text(json.dumps(view,allow_nan=False))
            secondary=temp/'sensitivity'
            secondary.mkdir()
            subprocess.run(['/Library/Frameworks/Python.framework/Versions/3.10/bin/python3',
                            str(Path(__file__).resolve()),str(temp/'sensitivity.json'),'--figures',str(secondary)],check=True)
            for figure in ['by-problem.png','by-instance.png']:
                path='all-three-'+figure
                os.replace(secondary/figure,temp/path)
                files.append(path)
        for name in files:
            os.replace(temp/name,out/f'cards-{name}')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('run',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--figures',type=Path)
    issue=parser.add_mutually_exclusive_group()
    issue.add_argument('--repeat2-failed',action='store_true')
    issue.add_argument('--deviation',help='Verified rule difference that allowed completion of repeat 2.')
    args=parser.parse_args()
    if args.figures:
        figures(read(args.run),args.figures)
    else:
        publish(args.run,args.out or args.run/'reports',args.repeat2_failed,args.deviation)
