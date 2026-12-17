"""Generate one frozen completion per distinct skill and evaluate closed CVRP routes."""
from pathlib import Path
import json, csv, sys, os, subprocess, re
import provider
ROOT=Path(__file__).resolve().parent
PKG=Path(__file__).resolve().parents[3] / 'src/skill_s/evaluation.py'
sys.path.insert(0,str(PKG.parent.parent))
from skill_s.evaluation import TASKS, CONTRACT, replay_cost
IDS=['A','B','C']
def generate(keyfile):
    text=(ROOT/'skills.md').read_text()
    (ROOT/'skills').mkdir(exist_ok=True)
    folder=ROOT/'frozen';folder.mkdir(exist_ok=True)
    provider.TASK=TASKS['cvrp']+'\n'+CONTRACT+'\nImplement exactly the supplied rule; break remaining ties by smallest city ID. No imports. Return Python code only.\nSkill:\n'
    for label in IDS:
        rule=re.search(r'\*\*'+label+r'\.\*\* (.+)',text)[1]
        (ROOT/'skills'/f'{label}.txt').write_text(rule+'\n')
        target=folder/"standalone" if label=="3B" else folder
        target.mkdir(exist_ok=True)
        provider.generate(target,label,keyfile)
        if target != folder:
            for ext in ("json","py"):
                (folder/f"{label}.{ext}").write_bytes((target/f"{label}.{ext}").read_bytes())
def score():
    maps=json.loads((ROOT/'instances.json').read_text())
    harness=PKG.read_text()+"""
import json,sys
source,instance=json.loads(sys.argv[1]); scope={}
try:
    exec(source,scope)
    actions=[]
    objective(instance,scope['select_next_node'],record=actions)
    print(json.dumps({'actions':actions}))
except Exception as exc:
    print(json.dumps({'error':str(exc)}))
"""
    records={m['id']:{'id':m['id'],'group':m['distribution'],'triplet':m['triplet']} for m in maps}
    runtime=ROOT.parents[2]/'work/wasmtools/runner.mjs'
    for label in IDS:
        source=(ROOT/'frozen'/f'{label}.py').read_text()
        payload={'harness':harness,'cases':[json.dumps([source,m]) for m in maps]}
        proc=subprocess.run(['node','--no-warnings','--v8-pool-size=1','--liftoff-only','--wasm-num-compilation-tasks=1','--wasm-max-mem-pages=2048',str(runtime)],input=json.dumps(payload),capture_output=True,text=True,timeout=180,check=True)
        traces=json.loads(proc.stdout)
        for m,t in zip(maps,traces,strict=True):
            records[m['id']][label]=replay_cost(m,t['actions']) if 'actions' in t else ''
        (ROOT/'frozen'/f'{label}-tours.json').write_text(json.dumps(traces))
        print('scored',label,flush=True)
    with (ROOT/'scores.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=['id','group','triplet',*IDS]); w.writeheader();w.writerows(records.values())

if __name__=='__main__':
    provider.TASK=TASKS['cvrp']+'\n'+CONTRACT+'\nImplement the supplied rule exactly. Return only Python.\n'
    provider.generate(ROOT/'frozen','B',sys.argv[1])
    score()
