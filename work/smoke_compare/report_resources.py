"""Summarize observed resources without spending model calls or replaying any heuristic."""
import json
from collections import Counter
from statistics import median
from report_scores import METHODS, read


def lines(path):
    if not path.exists(): return []
    data=path.read_text()
    # The active coordinator may be appending the next repetition.
    return [json.loads(row) for row in data.splitlines(keepends=True) if row.endswith('\n') and row.strip()]


def resource_record(root,ids):
    phases=('train','readout')
    usage=lines(root/'usage.jsonl')
    breakdown={m:{p:Counter() for p in phases} for m in METHODS}
    for row in usage:
        rid,m,p=row['arm'].split('/')
        if rid in ids and m in METHODS and p in phases:
            breakdown[m][p].update(calls=1,input_tokens=row['input_tokens'],output_tokens=row['output_tokens'])
    runs={}
    shortfalls=[]
    for rid in ids:
        runs[rid]={}
        for method in METHODS:
            by_phase={}
            for phase in phases:
                totals=Counter()
                if method=='Skill-S':
                    parent='members' if phase=='train' else 'fresh-designs'
                    paths=(root/rid/'skills'/parent).glob('*/*/replica-*/result.json')
                    for p in paths:
                        result=read(p);trials=result['design_trials']
                        totals.update(attempts=len(trials),attempt_case_rows=sum(len(t['gaps']) for t in trials),
                                      selection_case_rows=len(result.get('selection_gaps',[])))
                else:
                    pattern='history-*/training/*/complete' if phase=='train' else 'history-*/readout/*/replica-*/complete'
                    for folder in (root/rid/'native').glob(pattern):
                        if not (folder/'summary.json').is_file():continue
                        row=read(folder/'summary.json')
                        if phase=='readout' and row['scored_submissions'] < 3:
                            shortfalls.append({
                                'run':rid, 'method':method, 'history':folder.parents[3].name,
                                'family':folder.parents[1].name, 'replica':folder.parent.name,
                                'submitted':row['scored_submissions'], 'allowance':3,
                                'has_valid_program':bool(row.get('source')),
                                'source_record':str((folder/'summary.json').relative_to(root)),
                            })
                        totals.update(attempts=row['scored_submissions'],baselines=row['fixed_baselines'],
                                      probes=row['probes'],selection_case_rows=len(row.get('selection_gaps',[])))
                        for p in (folder/'trials').glob('*.json'):
                            trial=read(p)
                            if trial['kind'] in ('candidate','rejected'):totals.update(attempt_case_rows=len(trial['gaps']))
                by_phase[phase]=dict(totals)
            runs[rid][method]=by_phase
    cutoff=next((row['at'] for row in reversed(lines(root/'milestones.jsonl')) if row.get('repeat')==ids[-1]
                 and row.get('step')=='paired results complete'),None)
    samples=[r for r in lines(root/'host_samples.jsonl') if not cutoff or r['at']<=cutoff]
    cpu=[r['cpu_busy_percent'] for r in samples]
    host={'samples':len(cpu),'median':median(cpu) if cpu else None,'peak':max(cpu,default=None),
          'from':samples[0]['at'] if samples else None,'through':samples[-1]['at'] if samples else None}
    return {'phase_usage':breakdown,'has_usage_log':bool(usage),'recorded_work':runs,'cpu':host,
            'readout_shortfalls':sorted(shortfalls,key=lambda a:(ids.index(a['run']),a['history'],a['family'],a['replica'])),
            'protocol':read(root/'protocol.json') if (root/'protocol.json').is_file() else {}}
