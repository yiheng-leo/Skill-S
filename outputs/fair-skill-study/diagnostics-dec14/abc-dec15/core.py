"""Run this study in a new namespace; never update the previous run."""
import sys,os,hashlib,threading,shutil,time,json,fcntl
from pathlib import Path
HERE=Path(__file__).resolve().parent
OLD=HERE.parent
sys.path.insert(0,str(OLD))
import outer as x
import inner,cityu
from outer import env,assess,set_train as st,opt_runner as opt,skills,read,write,lock
from backend import _lock_file
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
OLD_SEEDS=tuple(x.SEEDS)
NEW_SEEDS=(91601,91602,91603)
SEEDS=OLD_SEEDS+NEW_SEEDS
S0=skills['simple']
BUDGETS=[36,72,144]
PANELS=['abc-skill-s-confirm-20261215-v1','abc-skill-s-progress-20261215-v1']
BASEIMPL=x.implementation
ORIGHEALTH=inner.health
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def panel(i=0):
    return assess.make_panel(env.benchmarks,panel_key=PANELS[i])
def base(s):
    assert s in SEEDS
    return HERE/f'seed-{s}'
def oldstate(s):
    return OLD/'outer'/'runs'/str(s)/'simple'/'set'/'state.json'
def oldopt(s,b,j):
    return OLD/'outer'/'runs'/str(s)/'simple'/'opt'/f'b{b}-k3'/str(j)
def optpath(s,b,j):
    if s in OLD_SEEDS and b<=72:return oldopt(s,b,j)
    return base(s)/'opt'/f'b{b}'/str(j)
def guard():
    if (HERE/'STOP').exists() or (OLD/'STOP').exists() or shutil.disk_usage(HERE).free<40.25*2**30:
        raise RuntimeError('Mac experiment STOP or storage below 40.25 GiB')
    ORIGHEALTH()

def verify():
    assert __debug__ and inner.F==('tsp','cvrp','bp')
    assert not (HERE/'STOP').exists()
    opt.pinned.check_inputs()
    h=read(OLD/'outer'/'manifest.json')
    assert all(x.stamp()[k]==h[k] for k in x.stamp())
    assert h['starting']['simple']==S0
    items=[*env.CASES['design'],*env.CASES['selection'],*panel(),*panel(1)]
    for s in OLD_SEEDS:
        items+=x.panel(s)
    items+=read(x.ROOT/'lace-rounds-v1/instances.json')['cases']
    ids=[env.digest({k:v for k,v in c.items() if k not in ('id','size','group','seed')}) for c in items]
    assert len(ids)==len(set(ids))
    for c in [panel(),panel(1)]:
        counts=Counter((f['family'],f['size'],f['group']) for f in c)
        assert len(counts)==12 and set(counts.values())=={10}
    args=dict(model=env.MODEL,starter=S0,seeds=SEEDS,panels={k:env.digest(panel(i))for i,k in enumerate(PANELS)},
              training=env.digest(env.CASES),baseline_revision=opt.pinned.REVISION,
              files={str(p.relative_to(OLD.parent)):sha(p) for p in [HERE/'protocol.md',HERE/'core.py',OLD/'outer.py',OLD/'opt_runner.py',OLD/'set_train.py',OLD/'inner.py',x.ROOT/'assess.py',x.ROOT/'forward_skill.py',x.ROOT/'mechanism.py',x.ROOT/'native_baseline.py',x.ROOT/'fair_shared.py',x.ROOT/'paired_train.py',x.ROOT/'stable_choice.py']},
              archived_inputs={str(p.relative_to(OLD)):sha(p)for s in OLD_SEEDS for p in [oldstate(s)]+[oldopt(s,b,i)/'history.json' for i in range(3) for b in (36,72)]})
    args['seeds']=list(args['seeds'])
    for b in BUDGETS:
        tags=['initial']
        for i in range(1,2*(b//9)+1):
            tags+=['fast-'+str(i)]
            if i>=4 and i%2==0:tags+=['slow-'+str(i//2)]
        assert sorted(x.ordinal(t,'opt',k,3)for k in range(3) for t in tags)==list(range(b))
    with _lock_file(HERE/'manifest.lock'):
        lock(HERE/'design.json',args)
    return args

def cached(s,tag):
    assert tag.startswith('impl/') and int(tag.split('/')[2])==s
    p=Path(tag+'.json')
    if s in OLD_SEEDS and tag.startswith('impl/train/') and (OLD/p).exists():
        return OLD/p
    return base(s)/p
def implementation(s,role,j,text):
    guard()
    assert s==active_seed
    tag='impl/'+role+'/'+str(s)+f'/{j:03d}/'+env.digest(text)[:24]
    p=cached(s,tag)
    if p.exists():
        row=read(p)
        assert row['skill']==text and row['tag']==tag
        if p.is_relative_to(OLD/'impl'):
            for f in inner.F:
                for n in (1,2):
                    req=read(OLD/'requests'/tag/'inner'/f/(str(n)+'.json'))['request']
                    assert req['model']==env.MODEL and req['seed']==x.evalseed(s,role,j,f,n)
                    assert req['messages'][-1]['content']==inner.prompt(text,f,row['trials'][f][0] if n==2 else None)
        return row
    return BASEIMPL(s,role,j,text)

class Ledger(cityu.Gateway):
    def request(self,payload,path,kind,arm):
        rel=path.relative_to(self.run_dir)
        assert rel.parts[0]=='requests' and rel.parts[1] in ('impl','ops')
        if rel.parts[1]=='impl':
            assert int(rel.parts[3])==active_seed and rel.parts[2] in ('train','abc_readout')
        phase='readout' if rel.parts[2]=='abc_readout' else 'train'
        return super().request(payload,path,kind,f'abc-{active_seed}/'+phase)

def begin(s):
    global active_seed
    active_seed=s
    p=base(s);p.mkdir(parents=True,exist_ok=True)
    inner.D=x.D=p
    inner.health=x.health=guard
    x.implementation=implementation
    guard()
    env._GW=Ledger(p)
    print('ready',s,env.MODEL,read(p/'resource.json'),flush=True)

def run_native(s,b):
    assert b in BUDGETS
    results=[]
    for k in range(3):
        guard()
        out=optpath(s,b,k)
        if (out/'final.json').exists():
            rec=read(out/'final.json')
        else:
            assert out.is_relative_to(base(s))
            h=x.Env('opt',s,'simple',b,3,k)
            rec=opt.run(h,s,k,S0,out,b//9)
        hist=read(out/'history.json')
        assert hist[0]['skill']==S0 and len(hist)==b//3 and hist[-1]['skill']==rec['skill']
        results.append(rec['skill'])
        print('native export',s,b,k,len(hist),flush=True)
    (base(s)/'exports').mkdir(exist_ok=True)
    lock(base(s)/'exports'/f'opt-{b}.json',results)
    print('finished native',s,b,flush=True)
def runjob(s,job):
    kind,cap=job.split(':');b=int(cap)
    if kind=='opt':
        run_native(s,b)
    elif kind in ('set','wide','random'):
        import candidates
        candidates.run(s,kind,b)
    elif kind=='test':
        import readout
        readout.run(s,b)
    else:raise ValueError('Unknown job')
def main():
    m=verify()
    if sys.argv[1]=='check':
        print('Locked panel and archive fingerprints',m['panels'],flush=True)
        return
    s=int(sys.argv[1]);work=sys.argv[2:]; assert work
    p=base(s);p.mkdir(exist_ok=True)
    with _lock_file(p/'run.lock'):
        begin(s)
        for j in work:
            print('begin',j,s,flush=True)
            runjob(s,j)
        print('complete',s,work,flush=True)
if __name__=='__main__':
    main()
