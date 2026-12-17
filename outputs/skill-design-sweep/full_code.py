"""Check budget conclusions with unrestricted Python and the original Skill-S search."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import statistics as st
import sys
from pilot import ROOT, FAMILIES, SETS, SKILLS, text_for, Gateway, MODEL, strip_fence, dump
from backend import worker
from skill_s.agent import design_heuristic, InvalidCandidate
from skill_s.evaluation import TASKS, CONTRACT, reference_cost

RESTART='restart' in sys.argv[1:]
DEPTHS=(5,) if RESTART else (1,3,5,10,15,20)
def run(arg):
    concept,family=arg
    name=('restart-' if RESTART else 'python-')+concept+'-'+family
    folder=ROOT/'python-scores'/name
    attempt=0
    def propose(prompt):
        nonlocal attempt
        attempt+=1
        tag=f'{name}/{attempt}'
        seed=int(sha256(tag.encode()).hexdigest()[:7],16)
        payload={'model':MODEL,'messages':[{'role':'system','content':'Write a compact deterministic Python heuristic. Return Python source only.'},{'role':'user','content':prompt}],
                 'max_tokens':2200,'temperature':0.7,'seed':seed,'user':'skill-sweep-'+str(seed)}
        res=gw.request(payload,ROOT/'calls'/(tag+'.json'),'full-python','pilot/train')
        return strip_fence(res['choices'][0]['message'].get('content') or '')
    def scores(source,split):
        cases=[i for i in SETS[split] if i['family']==family]
        key=sha256(source.encode()).hexdigest()
        path=folder/(split+'-'+key+'.json')
        if not path.exists():
            raw=worker(source,cases)
            dump(path,[{'score':100*(reference_cost(i)/r['cost']-1)} if 'cost' in r else r for r,i in zip(raw,cases,strict=True)])
        result=json.loads(path.read_text())
        if any('error' in r for r in result): raise InvalidCandidate(next(r['error'] for r in result if 'error' in r))
        return [r['score'] for r in result]
    def loss(source):return -st.mean(scores(source,'design'))
    result=design_heuristic(TASKS[family]+'\n'+CONTRACT,text_for(concept,'expanded'),budget=max(DEPTHS),propose=propose,evaluate=loss)
    points=[]
    for n in DEPTHS:
        valid=[(k,t) for k,t in enumerate(result.trials[:n],1) if t.loss is not None]
        if not valid: points.append({'n':n,'unavailable':'no valid design'});continue
        k,t=min(valid,key=lambda pair:pair[1].loss)
        point={'n':n,'selected':k,'design':-t.loss}
        for split in ('select','audit'):
            try:point[split]=st.mean(scores(t.source,split))
            except InvalidCandidate as exc:point[split+'_error']=str(exc)
        points.append(point)
    dump(ROOT/(name+'.json'),{'concept':concept,'family':family,'checkpoints':points,'valid':sum(t.loss is not None for t in result.trials)})
if __name__=='__main__':
    gw=Gateway(ROOT)
    with ThreadPoolExecutor(3) as ex:list(ex.map(run,[(c,f) for c in SKILLS for f in FAMILIES]))
