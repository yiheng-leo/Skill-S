"""Paired follow-up. One change: which heuristic is presented for revision."""
import learned_depth as study
from outer import *
import types
target=D/'best-parent'
def revised_path(tag,f):return target/tag/(f+'.json')
def extend(job):
    tag,f=job
    p=revised_path(tag,f)
    health()
    r=read(D/(tag+'.json'));_,_,s,j,uid=tag.split('/')
    control=read(study.path_for(tag,f))
    drafts=read(p) if p.exists() else r['trials'][f]
    assert drafts[:2]==control[:2]==r['trials'][f]
    for n in range(len(drafts)+1,11):
        prev=max(drafts,key=key)
        identical=prompt(r['skill'],f,prev)==prompt(r['skill'],f,control[n-2])
        seed=evalseed(int(s),'readout',int(j),f,n)
        if identical:
            req=read(D/f'requests/depth/{s}/{j}/{uid}/{f}/{n}.json')['request']
            assert req['seed']==seed and req['messages'][1]['content']==prompt(r['skill'],f,prev)
            h=control[n-1].copy()
        else:
            h=one(r['skill'],f,f'parent/{s}/{j}/{uid}/{f}/{n}',seed,prev)
        h.update(iteration=n,previous=prev['iteration'],reused=identical)
        drafts.append(h);write(p,drafts)
def run():
    target.mkdir(exist_ok=True);health()
    assert (study.root/'result.json').is_file()
    pairs={(s,a):study.names(s,a)for s,a in itertools.product(SEEDS,study.arms)}
    jobs=sorted(set((t,f)for ts in pairs.values()for t in ts for f in F))
    random.Random(2031).shuffle(jobs)
    lock(target/'plan.json',dict(seeds=list(SEEDS),methods=study.arms,runner=env.digest(Path(__file__).read_text()),
       name='Best-so-far vs last',control_hash=env.digest(read(study.root/'result.json')),jobs=len(jobs),
       note='Secondary development analysis after seeing results with last draft. Fixed final texts from 36-slot simple starter. Retain identical H1,H2. At drafts 3 through 10 pass the best eligible heuristic so far on the design panel rather than the last one, with its own design feedback. Same prompt, same paired requested model seed. Reuse the exact matching reply for identical prompts for both conditions. The 12 selection cases and readout never enter the prompt or choice. Aggregate 3 draws before taking best of 3 per case. Primary endpoint change in 10-draft set score relative to original, per method and seed. Secondary failure rate, gain including reimplementation, 5-draft results. Same data as earlier analysis, with a later service window. This cannot establish a final benchmark improvement.'))
    connect()
    with ThreadPoolExecutor(2)as pool:
        for i,_ in enumerate(pool.map(extend,jobs)):
            if i%18==17:print('completed',i+1,'of',len(jobs),flush=True)
    gather=types.FunctionType(study.gather.__code__,dict(study.gather.__globals__,path_for=revised_path),'gather')
    out={}
    for (s,a),tags in pairs.items():
        out[f'{s}-{a}']=v=gather(s,a,tags)
        print(s,a,'by depth',[(k,round(x['set'],3),round(x['held_gain'],3))for k,x in v.items()],flush=True)
    count=sum(not r['reused']for tag,f in jobs for r in read(revised_path(tag,f))[2:])
    write(target/'result.json',dict(rows=out,new_calls=count,opportunities=8*len(jobs)))
if __name__=='__main__':
    with (D/'parent.lock').open('a')as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);run()

