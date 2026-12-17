"""Paired development-only probe of the bin packing output contract for both methods."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import fmean
import json
import fair_shared as h

ROOT = Path(__file__).resolve().parent
OLD = ROOT.parent / 'convergence-study'
OUT = ROOT / 'interface-probe'
REMINDER = ("Implement your skill as an ordering of the given alternatives. The caller wants a "
            "list of finite numeric scores in the original order, including the last alternative. "
            "For three input alternatives, return three numbers. Higher means better. "
            "Convert any internal tie-break or tuple comparison to numeric ranks before returning.")


def select():
    chosen = []
    for method, folder in [('Skill-S', 'skills'), ('SkillOpt', 'skillopt-full')]:
        pool = {True: {}, False: {}}
        for file in sorted((OLD/'records'/folder).rglob('*.json')):
            row = json.loads(file.read_text())
            if row.get('mode') != 'sequential':
                continue
            errors = [t['error'] for t in row['trials']['bp']]
            bad = any('finite score' in e or 'not iterable' in e or "not 'tuple'" in e for e in errors)
            if not bad and any(errors):
                continue
            key = h.digest(row['skill'])
            pool[bad].setdefault(key, dict(key=key, method=method, skill=row['skill'],
                                           historical_contract_error=bad, origin=row['tag']))
        for bad in (False, True):
            ordered = sorted(pool[bad])
            if len(ordered) < 2:
                raise ValueError(f'Too few texts: {method}, {bad}')
            chosen.extend(pool[bad][key] for key in ordered[:2])
    return chosen


def probe(job):
    doc, rep, extra = job
    base = (h.evaluation.TASKS['bp']+'\n'+h.evaluation.CONTRACT+
            '\nUse the fixed skill below to write a feasible constructive heuristic. Return only compact Python code. No third-party packages or external state.\nFixed skill:\n'+doc['skill'])
    prompt = base+'\n\nOutput contract clarification:\n'+REMINDER if extra else base
    tag = f"interface-probe/{doc['key']}/{rep}/{int(extra)}/inner/bp/1"
    seed = int(h.digest(['interface-probe',doc['key'],rep])[:7],16)
    src = h.llm(tag,prompt,system='Write a deterministic compact Python heuristic.',seed=seed)
    scored = h.scored(src, 'design', 'bp')
    return dict(method=doc['method'], key=doc['key'], rep=rep, reminder=extra, tag=tag,
                valid=all('cost' in r for r in scored['raw']),
                mean=fmean(scored['scores']), errors=[r['error'] for r in scored['raw'] if 'error' in r][:1])


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    docs = select()
    h.save(OUT/'texts.json', docs)
    jobs = [(doc, rep, extra) for rep in (1,2,3) for doc in docs for extra in (False, True)]
    with ThreadPoolExecutor(2) as pool:
        rows = list(pool.map(probe, jobs))
    h.save(OUT/'results.json',rows)
    for method in ('Skill-S','SkillOpt'):
        for extra in (False,True):
            sample=[r for r in rows if r['method']==method and r['reminder']==extra]
            print(method, 'clarification',extra, 'valid',sum(r['valid'] for r in sample),'of',len(sample),'mean',round(fmean(r['mean'] for r in sample),2))
