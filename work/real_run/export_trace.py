"""Export skills, complete revision histories and evaluation scores from a saved Skill-S experiment."""
import argparse
import csv
import hashlib
import io
import json
import math
import os
import tempfile
import zipfile
from difflib import unified_diff
from pathlib import Path
from statistics import fmean

FAMILIES = ('tsp', 'cvrp', 'bp')

def read(path):
    return json.loads(path.read_text())

def patch(old, new, old_name, new_name):
    lines = unified_diff(old.splitlines(), new.splitlines(), fromfile=old_name, tofile=new_name, lineterm='')
    return ''.join(line + '\n' for line in lines)

class Files:
    def __init__(self, archive):
        self.archive = archive
        self.checksums = {}

    def write(self, name, content):
        if name in self.checksums:
            raise ValueError(f'Duplicate archive entry {name}')
        data = content if isinstance(content, bytes) else content.encode('utf8')
        self.archive.writestr(name, data)
        self.checksums[name] = hashlib.sha256(data).hexdigest()

    def json(self, name, data):
        self.write(name, json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + '\n')

    def table(self, name, rows):
        buf = io.StringIO(newline='')
        csv.writer(buf, lineterminator='\n').writerows(rows)
        self.write(name, buf.getvalue())

def export(root, target, partial=False):
    cfg = read(root/'config.json')
    manifest = read(root/'manifest.json')
    history = read(root/'history.json') if (root/'history.json').is_file() else []
    final = read(root/'summary.json') if (root/'summary.json').is_file() else {}
    ids = final.get('final_ids', [])
    expected = [f'g{g:03d}-s{s:03d}' for g in range(cfg['generations']+1) for s in range(cfg['population'])]
    members = {p.parent.name:read(p)['member'] for p in sorted((root/'skills').glob('*/member.json'))}
    if not partial and (set(expected)!=set(members) or len(history)!=cfg['generations']+1 or len(ids)!=cfg['population']):
        raise ValueError('Run is incomplete; use --partial only when you explicitly want an interim export.')
    if not root.is_dir() or target.is_dir():
        raise ValueError('Expected a run directory and an output ZIP filename.')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix='.zip', delete=False) as tmp:
        tmppath = Path(tmp.name)
    try:
        with zipfile.ZipFile(tmppath, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            files = Files(archive)
            files.json('config.json',cfg)
            files.json('manifest.json',manifest)
            files.json('history.json',history)
            if final:
                files.json('summary.json',final)
            if (root/'host_samples.jsonl').is_file():
                samples = [json.loads(l) for l in (root/'host_samples.jsonl').read_text().splitlines() if l.strip()]
                files.table('tables/host-usage.csv', [['utc_time','whole_host_cpu_busy_pct','one_minute_load']] +
                            [[s['at'],s['cpu_busy_percent'],s['load_1min']] for s in samples])
            files.write('README.md', (
                '# Skill-S experiment records\n\n'
                f'Completed candidate checkpoints included: {len(members)} of {len(expected)}. '
                f'Frozen final set size: {len(ids)}.\n\n'
                'The candidates folder contains every skill document, its differences relative to each outer-loop parent, and every inner design source. '
                'An inner patch compares each revision with the previous turn. The design-trials table also identifies the best available turn before each revision. '
                'Replica numbers start at zero to match the run checkpoints. Turns and case numbers start at one. Raw source files preserve their exact saved text. '
                'The final folder contains the selected Markdown documents and retained Python files for each independent replica. '
                'An unavailable retained program is indicated in the design-trials and replica-selection tables. '
                'The manifest holds the generated instances and the reference objective for every case. '
                'Tables report percentage gaps against the references. Lower values are better. A blank score marks an unavailable result. '
                'Each frozen skill score averages all repeats on that case and requires every repeat to succeed. '
                'The portfolio winner maps list every tied skill within numerical tolerance. '
                'SHA256SUMS covers every other entry.\n'
            ))
            lineage=[['skill','operator','parents','initial','final','survived_generations']]
            trial_rows=[['skill','family','replica','turn','best_turn_before','design_mean_gap_pct','retained','feedback']]
            design_rows=[['skill','family','replica','turn','case','design_gap_pct']]
            select_rows=[['skill','family','replica','case','selection_gap_pct','retained_turn','error']]
            select_means=[['skill','family','case','mean_of_replicas_gap_pct']]
            for label,m in members.items():
                if m['id']!=label:
                    raise ValueError(f'Mismatched skill ID at {label}')
                folder=f'candidates/{label}'
                files.write(f'{folder}/SKILL.md',m['skill'])
                gen_survived=[str(g['generation']) for g in history if label in g['survivors']]
                lineage.append([label,m['operator'],'|'.join(m['parents']),label.startswith('g000-'),label in ids,'|'.join(gen_survived)])
                for parent in m['parents']:
                    files.write(f'{folder}/changes-from-{parent}.diff',patch(members[parent]['skill'],m['skill'],f'{parent}/SKILL.md',f'{label}/SKILL.md'))
                if label in ids:
                    files.write(f'final/{label}/SKILL.md',m['skill'])
                for f in FAMILIES:
                    means=m['gaps'][f]
                    select_means.extend([label,f,i,score] for i,score in enumerate(means,1))
                    for rep in range(cfg['repeats']):
                        d=read(root/'skills'/label/f/f'replica-{rep}'/'result.json')
                        dest=f'{folder}/{f}/replica-{rep}'
                        trials=d['design_trials']
                        if len(trials)!=cfg['inner_budget']:
                            raise ValueError(f'Unexpected number of trial sources at {dest}')
                        valid=[(t['loss'],turn) for turn,t in enumerate(trials,1) if t['loss'] is not None]
                        kept=min(valid)[1] if valid else None
                        source=d['source']
                        expected_source=trials[kept-1]['source'] if kept is not None else None
                        if source!=expected_source or source!=m['heuristics'][f][rep]:
                            raise ValueError(f'Retained program mismatch at {dest}')
                        if source is not None:
                            files.write(f'{dest}/retained.py',source)
                            if label in ids:
                                files.write(f'final/{label}/{f}/replica-{rep}.py',source)
                        before=None
                        for num,t in enumerate(trials,1):
                            name=f'turn-{num:02d}.py'
                            files.write(f'{dest}/{name}',t['source'])
                            if num>1:
                                files.write(f'{dest}/turn-{num:02d}-changes.diff',patch(trials[num-2]['source'],t['source'],f'turn-{num-1:02d}.py',name))
                            trial_rows.append([label,f,rep,num,before,t['loss'],num==kept,t['feedback']])
                            design_rows.extend([label,f,rep,num,j,score] for j,score in enumerate(t['gaps'],1))
                            if t['loss'] is not None and (before is None or t['loss']<trials[before-1]['loss']):
                                before=num
                        select_rows.extend([label,f,rep,j,score,kept,d['selection_error']] for j,score in enumerate(d['selection_gaps'],1))
            files.table('tables/lineage.csv',lineage)
            files.table('tables/design-trials.csv',trial_rows)
            files.table('tables/design-by-case.csv',design_rows)
            files.table('tables/selection-by-replica.csv',select_rows)
            files.table('tables/selection-by-skill.csv',select_means)
            frozen={}
            test_rows=[['skill','family','replica','case','test_gap_pct','reference_cost']]
            test_means=[['skill','family','case','mean_of_replicas_gap_pct']]
            for path in sorted((root/'frozen-test').glob('*.json')):
                d=read(path)
                label=d['id']
                frozen[label]=d['test_gaps']
                files.json(f'frozen-test/{label}.json',d)
                for f in FAMILIES:
                    reps=d['replicate_gaps'][f]
                    for rep,scores in enumerate(reps):
                        refs=manifest['reference_objectives']['test'][f]
                        test_rows.extend([label,f,rep,j,score,ref] for j,(score,ref) in enumerate(zip(scores,refs,strict=True),1))
                    for j,(col,score) in enumerate(zip(zip(*reps,strict=True),d['test_gaps'][f],strict=True),1):
                        avg=fmean(col) if None not in col else None
                        if avg!=score:
                            raise ValueError(f'Replicate average mismatch at {label}/{f}/{j}')
                        test_means.append([label,f,j,score])
            if frozen:
                files.table('tables/frozen-test-by-replica.csv',test_rows)
                files.table('tables/frozen-test-by-skill.csv',test_means)
            if final:
                wins=[['set','family','case','best_gap_pct','all_winning_skill_ids','number_tied_for_best']]
                for group, labels in [('initial',final['initial_ids']),('final',ids)]:
                    for f in FAMILIES:
                        for j,col in enumerate(zip(*(frozen[k][f] for k in labels),strict=True),1):
                            score=min((v for v in col if v is not None),default=None)
                            names=[k for k,v in zip(labels,col) if v is not None and math.isclose(v,score,rel_tol=1e-11,abs_tol=1e-9)]
                            wins.append([group,f,j,score,'|'.join(names),len(names)])
                files.table('tables/held-out-winner-map.csv',wins)
            checksums=dict(files.checksums)
            files.write('SHA256SUMS',''.join(f'{sha}  {name}\n' for name,sha in sorted(checksums.items())))
        with zipfile.ZipFile(tmppath) as z:
            for name,sha in checksums.items():
                if hashlib.sha256(z.read(name)).hexdigest()!=sha:
                    raise ValueError(f'Written content failed checksum check: {name}')
        os.replace(tmppath,target)
        print(f'{target} ({len(checksums)+1} files, {len(members)} candidate skills, {len(ids)} final skills)')
    finally:
        tmppath.unlink(missing_ok=True)

if __name__=='__main__':
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('run_dir',type=Path)
    arg.add_argument('out_zip',type=Path)
    arg.add_argument('--partial',action='store_true',help='Explicitly export only completed candidate checkpoints available so far.')
    args=arg.parse_args()
    export(args.run_dir.resolve(),args.out_zip.resolve(),args.partial)
