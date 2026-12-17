"""Compare deployed decisions on identical states visited by a simple reference.

Reads only the old development design maps, selected programs, and trusted
evaluator source. Candidate code runs inside WASI, one CPU worker at a time.
"""
from collections import Counter
from itertools import combinations
import hashlib
import importlib.util
import json
import math
from operator import index
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/'convergence-study'
WORK=ROOT.parents[1]/'work'
sys.path.insert(0,str(WORK/'real_run'))
from backend import _lock_file
from wasm_cpython import SHA256
SRC=Path(__file__).resolve().parents[2] / 'src/skill_s/evaluation.py'
spec=importlib.util.spec_from_file_location('trusted_objective',SRC)
trusted=importlib.util.module_from_spec(spec)
spec.loader.exec_module(trusted)
FAMILIES=('tsp','cvrp','bp')
THRESHOLDS=(1e-6,.01,.05)
# The worker deliberately returns the reference choice to the runner, even
# after evaluating a different candidate. Its state sequence stays identical.
RUNNER = SRC.read_text()+'''
import json,sys
source,cases=json.loads(sys.argv[1])
out=[]
for c in cases:
    f=c['family']; rows=[]
    try:
        ns={'__name__':'candidate'}
        exec(compile(source,'<program>','exec'),ns)
        fn=ns[ENTRY[f]]
    except Exception:
        fn=None
    def probe(*args):
        ref=REFERENCES[f](*args)
        try:
            val=fn(*args)
            if f=='bp':
                bins=args[1]
                scores=tuple(float(x) for x in val)
                if len(scores)!=len(bins) or not all(map(math.isfinite,scores)): raise ValueError()
                code=bins[max(range(len(scores)),key=scores.__getitem__)]
            else:
                if isinstance(val,bool): raise ValueError()
                code=index(val)
            rows.append(code)
        except Exception:
            rows.append(None)
        return ref
    objective(c,probe)
    out.append(rows)
print(json.dumps(out))
'''


def read(p):return json.loads(p.read_text())


def reference_states(c):
    states=[]
    f=c['family']
    def record(*args):
        ans=trusted.REFERENCES[f](*args)
        if f=='bp':
            bins=args[1]
            choices=set(bins)
            costs=sorted(choices)
            ref=min(choices)
            assert ref==bins[max(range(len(ans)),key=ans.__getitem__)]
        else:
            cur,depot,available=args[:3]
            choices=set(available)
            costs=sorted(args[-1][cur][v] for v in available)
            # Include early returns in legal answers. The reference's ranking
            # compares customers, so we remove one-customer states below.
            if f=='cvrp' and cur!=depot:choices.add(depot)
            ref=ans
        ratio=None if len(costs)<2 else (costs[1]-costs[0])/max(costs[0],1e-12)
        states.append((c['id']+':'+str(len(states)),ref,choices,ratio))
        return ans
    trusted.objective(c,record)
    return states


def replay(source,cases):
    args=[shutil.which('node'),'--no-warnings','--v8-pool-size=1','--liftoff-only',
          '--wasm-num-compilation-tasks=1','--wasm-max-mem-pages=2048','--max-old-space-size=64',
          str(WORK/'wasmtools'/'runner.mjs')]
    request={'harness':RUNNER,'cases':[json.dumps([source,cases])]}
    with _lock_file(ROOT/'locks'/'cpu'):
        proc=subprocess.run(args,input=json.dumps(request),text=True,timeout=20,capture_output=True,
                            env={'PATH':'/usr/bin:/bin'},check=True)
    msg=json.loads(proc.stdout)[0]
    if not isinstance(msg,list) or len(msg)!=len(cases):
        raise RuntimeError(f'WASI response invalid: {str(msg)[:100]}')
    return msg


def sample_cases():
    groups={}
    for c in read(OLD/'instances.json')['design']:
        key=c['family'],c['group']
        group=groups.setdefault(key,[])
        if len(group)<2:group.append(c)
    return {f:[x for (family,_),l in groups.items() if family==f for x in l] for f in FAMILIES}


def programs():
    skill_s=read(OLD/'frozen.json')['Skill-S']
    for seed in (42,43,44):
        native=read(OLD/'opt-full'/f'seed-{seed}'/'frozen.json')['21']
        for method,b in [('Skill-S',skill_s[str(seed)]),('SkillOpt',native)]:
            yield method,seed,b['docs']



def forcing_result(case,step,alternative):
    # A single observed action is forced on the same prefix. All other actions
    # are taken by reference, including after the intervention. This measures a
    # local diagnostic, not the full candidate policy's trajectory.
    family=case['family']
    i=0
    def one(*args):
        nonlocal i
        here=i
        i+=1
        if here!=step:return trusted.REFERENCES[family](*args)
        if family=='bp':
            bins=args[1]
            pos=bins.index(alternative)
            return [float(j==pos) for j in range(len(bins))]
        return alternative
    return trusted.objective(case,one)-trusted.reference_cost(case)


def main():
    if hashlib.sha256((WORK/'wasmtools'/'python312.wasm').read_bytes()).hexdigest()!=SHA256:
        raise RuntimeError('Unexpected binary')
    panel=sample_cases()
    ref={f:[reference_states(c) for c in cases] for f,cases in panel.items()}
    gaps={}
    for f,groups in ref.items():
        ratios=[v for g in groups for _,_,_,v in g if v is not None]
        gaps[f]=dict(states=len(ratios),total=sum(map(len,groups)),
                     near={str(t):sum(v<=t for v in ratios) for t in THRESHOLDS})
    program_stats=[]; pair_stats=[];cache={};effects={}
    by_case={c['id']:c for maps in panel.values() for c in maps}
    for method,seed,docs in programs():
        for f in FAMILIES:
            actions=[]
            for slot,doc in enumerate(docs):
                src=doc['sources'][f]
                key=f,src
                if key not in cache:cache[key]=replay(src,panel[f])
                arr=cache[key]
                cnt=Counter()
                program={}
                for states,preds in zip(ref[f],arr,strict=True):
                    for (sid,reference,choices,ratio),pred in zip(states,preds,strict=True):
                        if ratio is None: continue
                        label='near' if ratio<=.05 else 'far'
                        if type(pred) is not int or pred not in choices:
                            cnt['invalid']+=1
                            continue
                        cnt['valid']+=1;cnt[label]+=1
                        if pred==reference:
                            cnt['agree']+=1;cnt[label+'_agree']+=1
                        else:
                            if (sid,pred) not in effects:
                                cid,step=sid.rsplit(':',1)
                                effects[sid,pred]=forcing_result(by_case[cid],int(step),pred)
                            effect=effects[sid,pred]
                            cnt['single_step_better' if effect< -1e-8 else 'single_step_worse' if effect>1e-8 else 'single_step_tied']+=1
                        program[sid]=pred
                actions.append(program)
                program_stats.append(dict(method=method,seed=seed,family=f,slot=slot,counts=cnt,valid_actions=program))
            pairs=Counter()
            for x,y in combinations(actions,2):
                common=x.keys()&y.keys()
                pairs['valid_pairs']+=len(common)
                pairs['agreement']+=sum(x[i]==y[i] for i in common)
            joint=set.intersection(*(set(z) for z in actions))
            pairs['valid_triples']=len(joint)
            pairs['all_three_same']=sum(len({z[i] for z in actions})==1 for i in joint)
            pair_stats.append(dict(method=method,seed=seed,family=f,counts=pairs))
    out=dict(cases={f:[c['id'] for c in rows] for f,rows in panel.items()},gaps=gaps,
             unique_executions=len(cache),programs=program_stats,pair_comparisons=pair_stats)
    for method in ('Skill-S','SkillOpt'):
        out[method]={}
        for f in FAMILIES:
            cnt=Counter()
            for row in program_stats+pair_stats:
                if (row['method'],row['family'])==(method,f):cnt.update(row['counts'])
            out[method][f]=dict(cnt)
    (ROOT/'action-probe.json').write_text(json.dumps(out,indent=2))
    print(json.dumps({k:out[k] for k in ('gaps','Skill-S','SkillOpt')},indent=2))


if __name__=='__main__':main()
