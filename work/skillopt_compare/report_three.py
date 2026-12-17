"""Pair archived Skill-S and AlgoEvo scores with completed SkillOpt repetitions."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'smoke_compare'))
from report_scores import GROUPS, PROBLEMS, NCASES, portfolio, run_stats, mean, read
from report import Pages, fmt
from report_layout import ACCENT, INK, L, R, register_fonts

METHODS = ('Skill-S','AlgoEvo','SkillOpt')
NAMES = ('TSP / familiar','TSP / clustered','CVRP / familiar','CVRP / tight capacity','Packing / transfer')
PLOT_PYTHON = sys.executable if importlib.util.find_spec('matplotlib') else '/Library/Frameworks/Python.framework/Versions/3.10/bin/python3'


def collect(old, new, partial):
    config=read(new/'protocol.json')
    mode=config['mode']
    if mode not in ('mixed','specialists'):
        raise ValueError(f'Unrecognised SkillOpt source arrangement {mode!r}')
    manifest_hash=sha256((old/'data-manifest.json').read_bytes()).hexdigest()
    if config.get('data_manifest_sha256',manifest_hash) != manifest_hash:
        raise ValueError('Different source and held-out data manifest.')
    prior_spec=read(old/'protocol.json')
    for key in ('repeat_seeds','data_seed','model'):
        if key in config and config[key]!=prior_spec[key]:
            raise ValueError(f'Incompatible protocol field {key}')
    cases, run_stats_map, ids, winners, resources, done_rows = {}, {}, [], {}, {}, {}
    decisions = {}
    for i in range(1,4):
        rid=f'repeat-{i}'
        oldrun=old/rid
        newrun=new/rid
        if not (newrun/'complete.json').is_file(): continue
        prior_path = oldrun / 'paired-results.json'
        if 'archived_results_sha256' in config and sha256(prior_path.read_bytes()).hexdigest() != config['archived_results_sha256'][rid]:
            raise ValueError(f'Archived comparison results changed for {rid}')
        prior=read(prior_path)
        done=read(newrun/'complete.json')
        if done['id'] != rid or prior['id']!=rid or done['method']!='SkillOpt':
            raise ValueError(f'Incompatible result identities in {rid}')
        combined={**prior['methods'],'SkillOpt':read(newrun/'test'/'test-scores.json')['gaps']}
        if set(combined)!=set(METHODS): raise ValueError(f'Method mismatch in {rid}')
        ids.append(rid); done_rows[rid]=done
        histories = [read(p) for p in (newrun / 'train').glob('slot-*/*/training-result.json')]
        if histories and (len(histories) != done['training_skills'] or any(len(h['actions']) != 3 for h in histories)):
            raise ValueError(f'Incomplete native SkillOpt edit histories for {rid}')
        if histories:
            decisions[rid] = dict(Counter(action for h in histories for action in h['actions']))
        cases[rid],run_stats_map[rid],winners[rid]={},{},{}
        res={m:{**prior['usage'][m]} for m in METHODS[:2]}
        res['SkillOpt']={'calls':done['train_calls']+done['readout_calls'],
                         'candidate_evaluations':done['training_drafts']+done['readout_drafts']}
        resources[rid]=res
        for method,blocks in combined.items():
            if set(blocks)!=set(GROUPS):raise ValueError(f'Missing condition for {rid}/{method}')
            slot_ids=set(blocks[GROUPS[0]])
            groups,group_winners={},{}
            for g in GROUPS:
                if set(blocks[g])!=slot_ids:raise ValueError(f'Slots changed within {rid}/{method}')
                groups[g],group_winners[g]=portfolio(blocks[g])
            cases[rid][method]=groups
            winners[rid][method]=group_winners
            run_stats_map[rid][method]=run_stats(groups)
    if not ids or (len(ids)!=3 and not partial):
        raise ValueError(f'{len(ids)} paired repetitions complete; final report requires three.')
    # Each record in usage.jsonl is a completed, provider-metered request.
    for line in (new/'usage.jsonl').read_text().splitlines():
        row=json.loads(line); rid,method,stage=row['arm'].split('/')
        if rid not in resources or method!='SkillOpt':continue
        u=resources[rid][method]
        u['logged_calls']=u.get('logged_calls',0)+1
        for k in ('input_tokens','output_tokens'):u[k]=u.get(k,0)+row[k]
    for rid in ids:
        u=resources[rid]['SkillOpt']
        if u.get('logged_calls',0)!=u['calls']:
            raise ValueError(f'SkillOpt usage ledger and completion counts differ for {rid}')
    overall={m:{g:[mean(v) for v in zip(*(cases[r][m][g] for r in ids),strict=True)]
                for g in GROUPS} for m in METHODS}
    return {'run_ids':ids, 'cases':overall,'per_run':run_stats_map,'run_cases':cases,'winners':winners,
            'aggregate':{m:run_stats(overall[m]) for m in METHODS},'resources':resources,'mode':mode,
            'completed':done_rows,'decisions':decisions,'upstream_commit':config.get('upstream_commit'),
            'manifest_sha256':manifest_hash,'model':prior_spec['model'],
            'token_caps':prior_spec['token_ceiling_per_arm_per_repeat']}


def export_csv(data, dest):
    with dest.open('w',newline='') as stream:
        out=csv.writer(stream)
        out.writerow(['instance','condition','case_in_condition',*[m+'_gap_pct' for m in METHODS],
                      *[f'{rid}_{m}_{field}' for rid in data['run_ids'] for m in METHODS for field in ('gap_pct','winning_slots')]])
        for j,g in enumerate(GROUPS):
            for i in range(NCASES):
                vals=[]
                for rid in data['run_ids']:
                    for m in METHODS:
                        vals.extend([data['run_cases'][rid][m][g][i], '|'.join(data['winners'][rid][m][g][i])])
                out.writerow([j*NCASES+i+1,g,i+1,*[data['cases'][m][g][i] for m in METHODS],*vals])


def ranking(aggregate):
    values={m:aggregate[m]['three_problem_mean'] for m in METHODS}
    if any(v is None for v in values.values()):return 'A ranking across all three methods requires complete case coverage.'
    ordered=sorted(values,key=values.get)
    if math.isclose(values[ordered[0]],values[ordered[1]],abs_tol=1e-8,rel_tol=0):
        return 'The leading methods tie on the equal-weight mean across the three problems.'
    difference=values[ordered[1]]-values[ordered[0]]
    return f'{ordered[0]} has the lowest equal-weight mean, {difference:.2f} percentage points below {ordered[1]}.'


def write_pdf(data,dest,out):
    ids=data['run_ids'];n=len(ids)
    appendix='complete' if n==3 else 'interim'
    label=f'Skill-S / AlgoEvo / SkillOpt   |   {appendix}   |   {n} of 3 repetitions'
    register_fonts();doc=Pages(out,label)
    doc.pdf.setTitle('Skill-S, AlgoEvo and SkillOpt')
    totals=data['aggregate']
    doc.start('Three skill methods','三种技能方法的测试结果')
    doc.para(ranking(totals),15,INK,'Bold')
    doc.para(f'{n} of 3 matched repetitions on the same 320 held-out instances. The score is '
             '100 × (cost / reference cost − 1). Lower values indicate shorter routes or fewer bins.')
    widths=[190,100,100,R-L-390]
    rows=[[f,*[fmt(totals[m]['problems'][f]) for m in METHODS]] for f in PROBLEMS]
    rows.append(['Three-problem mean',*[fmt(totals[m]['three_problem_mean']) for m in METHODS]])
    doc.table(['Test problem',*METHODS],rows,widths,boldlast=True)
    doc.h2('Performance on familiar and shifted cases')
    doc.table(['Test condition',*METHODS],
              [[label,*[fmt(totals[m]['groups'][g]) for m in METHODS]] for g,label in zip(GROUPS,NAMES,strict=True)],widths)
    doc.para('The familiar routing cases use the original distributions. Clustered TSP groups cities '
             'together. Tight-capacity CVRP reduces the vehicle capacity from 40 to 25. Packing first '
             'enters the experiment after the routing skills have been frozen.')
    doc.para('负数表示比参照方法更好。每类问题各占总平均的三分之一。聚类和小容量检验环境变化，装箱检验跨任务迁移。',11,ACCENT)

    doc.start('Scores by test instance','每个测试实例的结果')
    doc.figure(dest/'by-instance.png')
    doc.para('On each test case, average the three independent designs for each slot. Then take the '
             'lowest available slot average among ten. The graph averages that result across the matched repetitions.')
    doc.para('A slot needs three valid results on that case. If all ten slots fail, the case receives a missing '
             'score. Computing the plotted average requires a score from every included repetition.')
    doc.table(['Cases with a score',*METHODS],
              [[rid,*[str(data['per_run'][rid][m]['set_cases_valid'])+' / 320' for m in METHODS]] for rid in ids],widths)
    doc.para('每个测试题都可以由不同技能取得最佳成绩。这项指标需要在该题上尝试十个候选。',11,ACCENT)

    doc.start('Average score by problem','按问题类型比较均值与波动')
    doc.figure(dest/'by-problem.png')
    rows=[['Range of 3 problem means',*[fmt(totals[m]['problem_range'],' pp',False) for m in METHODS]],
          ['SD across 320 case means',*[fmt(totals[m]['case_sd'],' pp',False) for m in METHODS]]]
    doc.table(['Variation',*METHODS],rows,widths)
    doc.para('The range is the largest minus the smallest of the three problem averages. A smaller '
             'range makes the line flatter. The standard deviation describes the spread across individual '
             'cases. Each problem uses its own reference, which also affects the shape of these curves.')
    doc.para('百分点衡量相对得分之间的距离。曲线更平说明三类问题得分更接近。质量高低要看平均差距。',11,ACCENT)
    doc.table(['Mean by training repetition',*METHODS],
              [[rid,*[fmt(data['per_run'][rid][m]['three_problem_mean']) for m in METHODS]] for rid in ids],widths)

    doc.start('How the comparison was run','训练方法、测试预算与资源消耗')
    if data['mode']=='mixed':
        doc.para('In each repetition, ten independent SkillOpt training runs each learn one skill '
                 'document from mixed TSP and CVRP training. All ten documents are frozen before testing.')
    else:
        doc.para('In each repetition, SkillOpt independently trains ten task-specific TSP documents and '
                 'ten task-specific CVRP documents. Paired documents form ten slots. Each source problem '
                 'uses its own document and packing receives both frozen documents from the same slot.')
    doc.para('Recorded Skill-S and AlgoEvo results are paired with SkillOpt by repetition and by exact '
             'test instance. The source data contain 16 design and 32 validation cases per routing problem. '
             'Each frozen slot has 16 fresh practice cases per target problem for three independent '
             'heuristic searches of three drafts each. Each search keeps its best valid practice program.')
    doc.para(f'The common model is {data["model"]}. Each repetition allows 720 source-training and 270 '
             'fresh heuristic drafts per method. The references choose the nearest unvisited city for TSP, '
             'the nearest feasible customer for CVRP and the tightest fitting bin for packing.')
    rows=[]
    for key,label in [('candidate_evaluations','Scored drafts'),('calls','Model calls'),('input_tokens','Input tokens'),('output_tokens','Output tokens')]:
        rows.append([label,*[f"{sum(data['resources'][r][m][key] for r in ids):,}" for m in METHODS]])
    doc.table(['Observed across shown runs',*METHODS],rows,widths)
    counts=', '.join(f"{data['completed'][r]['training_drafts']} + {data['completed'][r]['readout_drafts']}" for r in ids)
    caps=data['token_caps']
    doc.para('SkillOpt training + fresh drafts in run order were '+counts+'. Each method had ceilings '
             f"of {caps['train']:,} training and {caps['readout']:,} fresh-design tokens per repetition.")
    doc.para('The case table comes from the archived paired-results.json files and the new SkillOpt '
             'test-scores.json files. Both experiments use the same saved instance and reference costs.',10.5)
    doc.para('相同的测试实例允许逐题比较。每次运行独立训练，已完成的两种方法使用存档结果。',11,ACCENT)

    doc.start('What the results tell us','怎样理解这次对照实验')
    doc.h2('What changed during training?')
    if data['mode'] == 'mixed':
        doc.para('Within each repetition, SkillOpt and Skill-S start from the same ten skill texts. '
                 'SkillOpt edits each one independently using feedback from both routing problems. '
                 'Skill-S can keep skills that work well together on different cases.')
    else:
        doc.para('SkillOpt starts each routing specialist from the matching TSP or CVRP section '
                 'of the Skill-S starter text for that slot and repetition.')
    doc.para('Microsoft SkillOpt runs three fast editing steps per document. A validation check can '
             'reject an edit. Each distinct document receives one independent heuristic search per '
             'routing problem for that check. The document with the best validation score goes to testing. '
             'This short run disables optional slow updates and meta-skill learning to fit the draft budget.')
    if set(data['decisions']) == set(ids):
        actions = sum((Counter(c) for c in data['decisions'].values()), Counter())
        accepted = sum(count for name, count in actions.items() if 'accept' in name)
        rejected = actions['reject']
        other = sum(actions.values()) - accepted - rejected
        doc.para(f'Across the completed repetitions, SkillOpt recorded {accepted} accepted edits, '
                 f'{rejected} rejections and {other} other steps. A rejected proposal leaves the previous skill available.')
    doc.h2('What does best-of-ten measure?')
    doc.para('Every method can try ten frozen slots on every test instance. The best slot can change '
             'from one instance to the next. This measures the coverage of the set when all ten are '
             'evaluated. Using it with a budget of one slot would require a way to choose that slot in advance.')
    doc.h2('How new was the transfer task?')
    doc.para('The routing skills first encounter packing after they are frozen. Their agents then receive '
             '16 packing practice instances to design programs before the 64 held-out packing cases. '
             'This tests transfer with practice. The same historical test set serves all three methods, '
             'so the comparison adds a baseline to the original experiment.')
    doc.para('三个步骤衡量短预算下的结果。十选一衡量技能集能覆盖多少种情况。装箱结果包含冻结后的练习机会。',11,ACCENT)
    if data['upstream_commit']:
        doc.para('Microsoft SkillOpt source revision '+data['upstream_commit'][:12]+'. '
                 'The run protocol records the model, data fingerprint, budget and training splits.',10.5)
    doc.finish()


def publish(old,new,out,partial=False):
    data=collect(old,new,partial)
    n=len(data['run_ids'])
    prefix='three-way-' if n==3 else f'interim-{n}-of-3-three-way-'
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as stage:
        d=Path(stage)
        export_csv(data,d/'case-scores.csv')
        raw=d/'metrics.json'
        raw.write_text(json.dumps({k:v for k,v in data.items() if k not in ('winners','run_cases')},indent=2,allow_nan=False)+'\n')
        subprocess.run([PLOT_PYTHON,str(HERE/'figures_three.py'),str(raw),str(d)],check=True)
        write_pdf(data,d,d/'report.pdf')
        from pypdf import PdfReader
        pages=PdfReader(d/'report.pdf').pages
        if len(pages)!=5 or any('SkillOpt' not in p.extract_text() for p in pages):
            raise ValueError('Incomplete PDF')
        for name in ('case-scores.csv','metrics.json','by-instance.png','by-problem.png','report.pdf'):
            os.replace(d/name,out/(prefix+name))
    return out/(prefix+'report.pdf')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('old',type=Path); parser.add_argument('new',type=Path)
    parser.add_argument('--out',type=Path); parser.add_argument('--partial',action='store_true')
    a=parser.parse_args(); print(publish(a.old,a.new,a.out or a.new/'reports',a.partial))
