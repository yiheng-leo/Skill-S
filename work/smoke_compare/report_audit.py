"""Read-only descriptive checks of programs in held-out winning slots. Never execute source."""
import ast
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from report_scores import GROUPS, METHODS, read

FAMILY = dict(zip(GROUPS, ('tsp','tsp','cvrp','cvrp','bp'), strict=True))
META_NAMES = {'test_set','test_cases','test_data','test_seed','case_seed','case_id','instance_id',
              'heldout','held_out','reference_cost','reference_objectives','target_cost','reference_gap'}
FUTURE_NAMES = {'future_items','next_items','all_items','remaining_items','upcoming_items','item_sequence'}
MODULES = {'inspect':'runtime inspection','os':'external system interface','pathlib':'external system interface',
           'io':'external system interface','sys':'runtime inspection','random':'randomness',
           'secrets':'randomness','time':'clock use','datetime':'clock use'}
CALL_NAMES = {'open':'file access','globals':'ambient state access','locals':'local state inspection',
              'eval':'dynamic code evaluation','exec':'dynamic code evaluation','getattr':'dynamic attribute access',
              '__import__':'dynamic import','urandom':'randomness','_getframe':'runtime inspection',
              'currentframe':'runtime inspection'}
LOOKUP_FILES = ('test-scores.json','paired-results.json','data-manifest.json','report_input.json')


def indicators(source,family):
    """Locations are review prompts. Local names or an unused import may be benign."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return [{'kind':'unparsed source','lines':[]}]
    bucket = defaultdict(set)
    for node in ast.walk(tree):
        def flag(kind):
            bucket[kind].add(node.lineno)
        if isinstance(node, (ast.Import,ast.ImportFrom)):
            names = [node.module or ''] if isinstance(node,ast.ImportFrom) else [a.name for a in node.names]
            for name in names:
                group = MODULES.get(name.split('.')[0])
                if group: flag(group)
        if isinstance(node, ast.Call):
            key = getattr(node.func,'id',getattr(node.func,'attr',''))
            if key in CALL_NAMES: flag(CALL_NAMES[key])
        if isinstance(node,(ast.Global,ast.Nonlocal)):
            flag('state outside the function')
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and any(
            isinstance(arg,(ast.Dict,ast.List,ast.Set)) for arg in node.args.defaults + node.args.kw_defaults):
            flag('mutable function default')
        if isinstance(node,ast.Name) and isinstance(node.ctx,ast.Load):
            name=node.id.lower()
        elif isinstance(node,ast.Attribute):
            name=node.attr.lower()
        elif isinstance(node,ast.Constant) and isinstance(node.value,str):
            name=node.value.lower()
        else:
            continue
        if name in META_NAMES or any(name.endswith(f) for f in LOOKUP_FILES): flag('test or reference metadata name')
        if family=='bp' and name in FUTURE_NAMES: flag('possible future-item reference')
    return [{'kind':k,'lines':sorted(lines)} for k,lines in sorted(bucket.items())]


def program_path(root,rid,method,slot,family,rep):
    if method=='Skill-S':
        return root/rid/'skills'/'fresh-designs'/slot/family/f'replica-{rep}'/'result.json'
    if not slot.isdecimal() or not 0 <= int(slot) < 10:
        raise ValueError(f'Unrecognized frozen AlgoEvo history index {slot}')
    return root/rid/'native'/f'history-{int(slot)+1:02}'/'readout'/family/f'replica-{rep+1}'/'complete'/'summary.json'


def audit_winners(scored,root):
    totals={}
    entries=[]
    for method in METHODS:
        checked=missing=0
        winning_programs=set(); flagged_programs=set(); analyzed_cases=set(); flagged_cases=set()
        flags=Counter()
        for rid in scored['run_ids']:
            selected=defaultdict(list)
            for group in GROUPS:
                for i,winners in enumerate(scored['winners'][rid][method][group]):
                    for slot in winners:
                        selected[slot,FAMILY[group]].append((group,i+1))
            for (slot,family),cases in sorted(selected.items()):
                for rep in range(3):
                    path=program_path(root,rid,method,slot,family,rep)
                    source=read(path).get('source') if path.exists() else None
                    if not isinstance(source,str) or not source.strip():
                        missing+=1
                        continue
                    checked+=1
                    winning_programs.add(sha256(source.encode()).hexdigest())
                    analyzed_cases.update((rid,*c) for c in cases)
                    flagged=indicators(source,family)
                    if flagged:
                        flags.update(f['kind'] for f in flagged)
                        flagged_programs.add(sha256(source.encode()).hexdigest())
                        flagged_cases.update((rid,*c) for c in cases)
                        entries.append({'repeat':rid,'method':method,'family':family,'slot':slot,
                                        'design_replica':rep+1,'source_record':str(path.relative_to(root)),
                                        'source_sha256':sha256(source.encode()).hexdigest(),
                                        'winning_instances_including_ties':cases,'indicators':flagged})
        totals[method]={'winning_replica_records_checked':checked,'missing_replica_records':missing,
                        'distinct_sources_checked':len(winning_programs),'distinct_sources_flagged':len(flagged_programs),
                        'scored_search_case_pairs':len(analyzed_cases),'search_case_pairs_with_flagged_winner':len(flagged_cases),
                        'flagged_replica_records':sum(e['method']==method for e in entries),'indicator_counts':dict(flags)}
    return {'method_totals':totals,'flagged_records':entries,
            'scope':'All three practice-selected programs backing each winning slot. Ties are included.',
            'interpretation':'Static audit indicators identify review leads. They do not establish access, executed control flow, or an effect on the score. Scores and winners are unchanged.'}
