"""Score fixed readout programs across all three panels. Never generates code or trains."""
from inner import D,health,lock,read,env,save,fcntl,time,hashlib
from assess import make_panel,score_draw
from outer_summary import SEEDS,metrics,avg,stdev
import itertools,sys
o=D/'outer'
families=['set','opt','evo','trace']
groups=['simple-unchanged']+[f'simple-{b}-3-{a}'for b in (36,72)for a in families]
def spec():
    return dict(seeds=list(SEEDS),groups=groups,hash=hashlib.sha256((D/'cross_panels.py').read_bytes()).hexdigest(),
      note='Secondary check set before first readout. All training seeds evaluated on the same 3 panels, with the same frozen readout programs used for each panel. Separate how much scores vary with the cases from joint training + implementation effects. No new API calls. Nine cells are crossed, not nine independent seeds. No tuning based on these checks.')
def recompute(d):
    fields=['set','fixed','gain','held_set','held_gain','single_draw','failures']
    out={}
    for label in groups:
        if not all(f'{label}/{s}/{p}' in d for s,p in itertools.product(SEEDS,repeat=2)):continue
        out[label]={}
        for k in fields:
            x=[[d[f'{label}/{s}/{p}'][k]for p in SEEDS]for s in SEEDS]
            a=list(map(avg,x));b=list(map(avg,zip(*x)))
            out[label][k]=dict(by_seed=a,by_panel=b,seed_sd=stdev(a),panel_sd=stdev(b),mean=avg(a))
    return out
def main(watch=False):
    health()
    lock(D/'cross-plan.json',spec())
    p=read(o/'manifest.json')['panels']
    panels={s:make_panel(env.benchmarks,panel_key=f'skill-s-20261214-diagnostic-v1-{s}')for s in SEEDS}
    assert {str(k):env.digest(v)for k,v in panels.items()}==p
    target=D/'cross-panels.json'
    data=read(target)['data'] if target.exists()else {}
    while True:
        for group in groups:
            for s in SEEDS:
                base=f'{s}-{group}.json'
                if not (o/'scores'/base).is_file():continue
                for k in SEEDS:
                    id=f'{group}/{s}/{k}'
                    if id in data:continue
                    rows=read(o/'scores'/base)['rows']
                    assert len(rows)==9
                    docs=read(o/'frozen'/base)
                    draws=[]
                    for i,r in enumerate(rows):
                        health()
                        obj=read(D/(r['tag']+'.json'))
                        assert obj['skill']==docs[i//3] and obj['tag']==r['tag']
                        if s==k:z=r['scores']
                        else:z,_=score_draw(obj['sources'],panels[k],env,output=o)
                        draws.append(z)
                    v=metrics([draws[i:i+3]for i in (0,3,6)])
                    data[id]=v
                    save(target,dict(data=data,summary=recompute(data)))
                    if len(data)%9==0:print('checked',s,group,len(data),flush=True)
        if len(data)==len(groups)*9 or not watch:break
        if (D/'STOP').exists():break
        with (D/'outer.lock').open('r') as f:
            try:fcntl.flock(f,fcntl.LOCK_SH|fcntl.LOCK_NB);break
            except BlockingIOError:pass
        time.sleep(180)
        health()
if __name__=='__main__':main('--watch' in sys.argv)

