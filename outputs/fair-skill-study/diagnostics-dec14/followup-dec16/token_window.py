"""Local prospective token checkpoint sensitivity. No effect on A/B/C or confirmation."""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):os.environ[k]='1'
import trial as t
from trial import HERE,read,write,lock,c,selection,env,metrics_abc as met
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from statistics import fmean
import sys,math,functools,random,subprocess
import numpy as np
import ledger,scoring,probe_summary,allocation
HOME=HERE/'token-window'
ROLE='shared_token_eval'
LO,HI=184235,797757
METHODS=('set','opt','coarse','short','ceiling')
def root(s):
    assert s in c.SEEDS
    return HOME/str(s)
def guard():
    if (HOME/'STOP').exists():raise RuntimeError('Stopped')
    t.guard()
@functools.cache
def panel():
    cases=c.assess.make_panel(env.benchmarks,panel_key='token-axis-20261216-v1')
    def key(y):
        return env.digest({k:v for k,v in y.items() if k in ('family','coordinates','depot','demands','capacity','items')})
    other=[*env.CASES['design'],*env.CASES['selection'],*c.panel(),*c.panel(1),*t.panel(t.DEV[0]),*t.panel(t.CONF[0]),*allocation.panel()]
    other+=read(c.x.ROOT/'lace-rounds-v1/instances.json')['cases']
    for s in c.OLD_SEEDS:other.extend(c.x.panel(s))
    assert len(cases)==len(set(map(key,cases)))==120 and not set(map(key,cases))&set(map(key,other))
    assert all(v['family']==met.F[j//40]for j,v in enumerate(cases))
    return cases
@functools.cache
def book():return ledger.Book()
def exact(s,b):
    # Reconstruct every synchronized step without using subsequent edits.
    traces=selection.opt_history(s,b)
    coarse=book().stream(s,'opt',b)
    seen=set();paid=set();total=0;out=[]
    for i,step in enumerate(zip(*traces),1):
        tags=[]
        for j,r in enumerate(step):
            ops=book().opt_by_stage[s,b,j,r['stage']]
            assert not set(ops)&paid
            paid.update(ops)
            proposed=r['proposed_tag']
            if proposed and proposed not in seen:
                seen.add(proposed);paid.update(book().impl(s,proposed))
            tags.append([r['tag']])
            assert r['tag'] in seen and r['skill']==read(c.cached(s,r['tag']))['skill']
        before=total
        total=book().charge(paid)['tokens']
        assert total>=before
        if i%2==0:
            step0=coarse[i//2-1]
            assert total==step0['train_tokens']and tags==step0['retained']
            assert len(seen)==step0['draws']
        out.append(dict(budget=i*3,train_tokens=total,retained=tags,draws=len(seen)))
    return out
def pick(path,level,above=False):
    if above:return next(v for v in path if v['train_tokens']>=level)
    return next(v for v in reversed(path)if v['train_tokens']<=level)
def key(m,i):
    # Two identical trios can occur at different checkpoints, charged only once in physical reads.
    return m+'-'+str(i)
def compute(s):
    u=exact(s,144);short=exact(s,36)
    menus={'set':book().stream(s,'set',144),'opt':u,'coarse':u[1::2],'short':short,'ceiling':u}
    rows={};docs={}
    for m,allrows in menus.items():
        assert allrows[0]['train_tokens']<=LO and allrows[-1]['train_tokens']>=HI
        grid={LO,HI}|{v['train_tokens']for v in allrows if LO<=v['train_tokens']<=HI}
        steps=set()
        for val in sorted(grid):
            steps.add(pick(allrows,val,m=='ceiling')['budget'])
            if val<HI:steps.add(pick(allrows,val+.5,m=='ceiling')['budget'])
        found=[]
        for it in allrows:
            if it['budget'] not in steps:continue
            row={k:it[k]for k in ('budget','train_tokens','draws')}
            name=key(m,row['budget'])
            row['name']=name
            found.append(row)
            texts=[]
            for group in it['retained']:
                observations=[read(c.cached(s,t)) for t in group]
                assert len(set(z['skill']for z in observations))==1
                texts.append(observations[0]['skill'])
            assert len(texts)==3
            docs[name]=texts
        for val in sorted(grid):
            assert pick(found,val,m=='ceiling')['budget']==pick(allrows,val,m=='ceiling')['budget']
        rows[m]=found
    return dict(seed=s,docs=docs,menus=rows)
def makejobs(s,fixed):
    refs={};todo={}
    for label,slots in fixed['docs'].items():
        occ=Counter()
        grid=[]
        for doc in slots:
            if not isinstance(doc,str):raise ValueError('text missing')
            tags=[]
            for r in range(3):
                i=3*occ[doc]+r
                tag=f'impl/{ROLE}/{s}/{i:03d}/'+env.digest(doc)[:24]
                assert todo.setdefault(tag,(i,doc))==(i,doc)
                tags.append(tag)
            grid.append(tags);occ[doc]+=1
        assert len({z for a in grid for z in a})==9
        refs[label]=grid
    return refs,todo
def freeze(commit):
    t.verify()
    z={'code':c.sha(HERE/'token_window.py'),'plan':c.sha(HERE/'token-window.md'),'panel':env.digest(panel()),
       'lo':LO,'hi':HI,'parent':env.digest(read(HERE/'manifest.json'))}
    lows=[];highs=[];total=0
    for s in c.SEEDS:
        for m in ('set','opt'):
            rows=book().stream(s,m,144)
            lows.append(rows[0]['train_tokens']);highs.append(rows[-1]['train_tokens'])
        choice=compute(s)
        refs,todo=makejobs(s,choice)
        assert all(any(k.startswith(m+'-')for k in refs) for m in METHODS)
        z[str(s)]=env.digest(choice)
        count=len(todo)*6;total+=count
        print(s,'prefixes',len(refs),'calls',count)
        if commit:
            root(s).mkdir(parents=True,exist_ok=True)
            lock(root(s)/'fixed.json',choice)
    assert (LO,HI)==(max(lows),min(highs))
    print('Exact calls across all six seeds',total)
    assert total<3400
    z['calls']=total
    if commit:lock(HOME/'manifest.json',z)
    print('Verified all menus and prefix costs',env.digest(z))
def fixed(s):
    obj=read(HOME/'manifest.json')
    assert obj['code']==c.sha(HERE/'token_window.py')and obj['plan']==c.sha(HERE/'token-window.md')
    assert obj['parent']==env.digest(read(HERE/'manifest.json'))and obj['panel']==env.digest(panel())
    v=read(root(s)/'fixed.json')
    assert obj[str(s)]==env.digest(v)
    return v
class Gateway(c.cityu.Gateway):
    def request(self,payload,path,kind,arm):
        rel=path.relative_to(self.run_dir).parts
        assert rel[:4]==('requests','impl',ROLE,self.run_dir.name)
        return super().request(payload,path,kind,'tokentest-'+self.run_dir.name+'/readout')
def run(s):
    t.verify()
    b=root(s)
    refs,todo=makejobs(s,fixed(s))
    with c._lock_file(b/'run.lock'):
        if (b/'done.json').exists():return
        c.inner.D=c.x.D=b
        c.inner.health=c.x.health=guard
        guard()
        env._GW=Gateway(b)
        order=sorted(todo)
        random.Random(398071+s).shuffle(order)
        def search(k):
            j,doc=todo[k]
            assert c.BASEIMPL(s,ROLE,j,doc)['tag']==k
        with ThreadPoolExecutor(2)as group:
            for i,_ in enumerate(group.map(search,order)):
                if i%8==0:print(s,'developed',i+1,len(order),flush=True)
        for k in order:
            guard()
            dest=b/'cases'/(env.digest(k)+'.json')
            if dest.exists():continue
            row=read(b/(k+'.json'))
            vals,err=c.assess.score_draw(row['sources'],panel(),env,output=HOME/'evaluation')
            assert len(vals)==120 and len(err)==vals.count(-100)
            write(dest,dict(tag=k,stamp=env.digest(row),scores=vals,selection=row['selection'],errors=err))
        lock(b/'done.json',dict(seed=s,refs=refs))
        print('done',s,len(order))
def launch(ids):
    os.nice(14)
    assert ids and len(ids)==len(set(ids))
    def worker(s):
        fixed(s)
        with (root(s)/'run.log').open('a',buffering=1)as h:
            r=subprocess.run([sys.executable,'-Bu',__file__,'worker',str(s)],stdout=h,stderr=subprocess.STDOUT)
        print(s,r.returncode,flush=True);return r.returncode
    with ThreadPoolExecutor(3)as pool:status=list(pool.map(worker,ids))
    raise SystemExit(int(any(status)))
if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1] in ('freeze','check'):freeze(sys.argv[1]=='freeze')
    elif sys.argv[1]=='worker':run(int(sys.argv[2]))
    else:launch(list(map(int,sys.argv[1:])))

