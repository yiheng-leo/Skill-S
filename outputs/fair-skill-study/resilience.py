"""Two automated final choices on archived candidates. Only 'run' can start live calls."""
import os
for k in ('OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
from itertools import combinations
from pathlib import Path
from statistics import fmean
import sys,hashlib,shutil,fcntl
from unittest.mock import patch
from assess import ROOT,read,write,digest
from replicate_hybrid import lock_json
from run_gap import Stage,fresh
from measure_round import fetch,report
OUT=ROOT/'resilience-study'
ARMS=('max_only','hold_one_out')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def choice(members):
    pool={}
    for m in members:pool.setdefault(m['skill'],m)
    def score(trio):
        # Exact records can be reconstructed from the mean and conservative score.
        def invalid(m):
            return any(4*r-3*v<=-100+1e-8 for v,r in zip(m['design_both'],m['robust_d'],strict=True))
        bad=sum(map(invalid,trio))
        def split(key):
            pairs=[sorted(row,reverse=True)[:2] for row in zip(*(m[key] for m in trio),strict=True)]
            return fmean(u for u,_ in pairs),fmean((2*u+v)/3 for u,v in pairs)
        a,b=split('robust_d'),split('robust_s')
        return (-bad,tuple(round((x+y)/2,10) for x,y in zip(a,b)),round(fmean(m['individual'] for m in trio),10))
    scored=[(score(t),t) for t in combinations(pool.values(),3)]
    return {arm:max(scored,key=lambda z:(z[0][0],z[0][1][i],z[0][2]))[1] for i,arm in enumerate(ARMS)}
class S(Stage):
    @property
    def out(self):return OUT/self.name
def tags(docs,ns):
    return {f'{ns}/{s}/{j}/{r}/{digest(t)[:24]}' for group in docs.values() for s,trio in group.items() for j,t in enumerate(trio) for r in (1,2,3)}
def prepare():
    assert shutil.disk_usage(ROOT).free>40.12*2**30
    jobs=[];missing=set()
    for method in ('forward','mechanism','confirm'):
        src=ROOT/(method+'-study'); ref=ROOT/('confirm-study' if method=='confirm' else 'forward-study')
        ns='fair-confirm-readout' if method=='confirm' else 'fair-forward-readout'
        for first in ((701,801) if method=='confirm' else (501,601)):
            old=ref/f'cohort-{first}'
            st=S(f'{method}/cohort-{first}',tuple(range(first,first+3)),36,3,40,'',ns,ARMS)
            panel=read(old/'instances.json')
            assert digest(panel)==read(ref/'locked.json')['panels'][f'cohort-{first}']
            lock_json(st.out/'instances.json',panel)
            docs={m:{} for m in ARMS};ids={};states={}
            for seed in st.seeds:
                path=src/f'seed-{seed}'/('' if method=='mechanism' else 'set')/'state.json'
                members=read(path)['members'];s=str(seed);assert len(members)==18
                states[s]=sha(path);ids[s]={}
                starters=[m['skill'] for m in members[:3]]
                assert starters==read(ROOT/'neutral-study/common.json')
                for key,team in choice(members).items():
                    texts=[m['skill'] for m in team]
                    fill=iter(t for t in texts if t not in starters)
                    arranged=[t if t in texts else next(fill) for t in starters]
                    docs[key][s]=arranged;ids[s][key]=[next(m['id'] for m in team if m['skill']==t) for t in arranged]
            plan=dict(panel_sha=digest(panel),ids=ids,state=states,rule=sha(Path(__file__)),plan=sha(OUT/'plan.md'))
            f=dict(plan=plan,docs=docs,signature=digest([plan,docs]))
            lock_json(st.out/'frozen.json',f);jobs.append((st,f,method,old))
            missing.update(t for t in tags(docs,ns) if not (ROOT/'records'/(t+'.json')).exists())
            print(st.name,ids,flush=True)
    print('Missing evaluations',len(missing),'up to',6*len(missing),'new model calls',flush=True)
    return jobs
def work(run=False):
    with (OUT/'run.lock').open('a') as fp:
        fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
        jobs=prepare();bank={}
        if run:
            from confirm_run import guard
            import fair_shared as env
            guard()
            original=env.llm
            def model(tag,*args,**kwargs):
                guard()
                p=tag.split('/')
                assert p[0] in ('fair-forward-readout','fair-confirm-readout') and len(p)==8 and p[5]=='inner' and 'seed' not in kwargs
                return original(tag,*args,seed=int(env.digest([p[0],*p[1:4],*p[-2:]])[:7],16),**kwargs)
            with patch.object(env,'llm',model):
                for st,f,_,_ in jobs:
                    guard()
                    if not (st.out/'scores.json').exists():fresh(st,f,2)
                    print('Scored',st.name,flush=True)
        for st,f,method,old in jobs:
            by=bank.setdefault(method,{})
            panel=read(st.out/'instances.json')
            fetch(st.out,by,panel);fetch(old,by,panel)
            if method=='mechanism':fetch(ROOT/'mechanism-study'/old.name,by,panel)
        for k,by in bank.items():
            print(k)
            report(by,ARMS[1],OUT/k)
if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare()
    elif sys.argv[1] in ('run','report'):work(sys.argv[1]=='run')
