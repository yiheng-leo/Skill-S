"""Extra Skill-S diagnostic. Keep the earlier outer run and the first ten drafts unchanged."""
from outer import *
import learned_depth as old
from outer_summary import metrics
dest=D/'trained20'
def srcfile(tag,f):return dest/tag/(f+'.json')
def getjobs():
    tags={str(s):old.names(s,'set') for s in SEEDS}
    jobs=sorted((tag,f)for group in tags.values()for tag in group for f in F)
    assert len(set(jobs))==len(jobs)==81
    for tag,f in jobs:
        z=read(old.path_for(tag,f))
        assert len(z)==10 and [r['iteration']for r in z]==list(range(1,11))
    return tags,jobs
def extend(job):
    tag,f=job
    first=read(old.path_for(tag,f))
    _,_,s,j,uid=tag.split('/')
    doc=read(D/(tag+'.json'))['skill']
    p=srcfile(tag,f)
    ext=read(p)if p.exists()else []
    z=first+ext
    assert [r['iteration']for r in ext]==list(range(11,len(z)+1))
    for i in range(len(z)+1,21):
        health()
        t=one(doc,f,f'trained20/{s}/{j}/{uid}/{f}/{i}',evalseed(int(s),'readout',int(j),f,i),z[-1])
        assert len(t['design'])==28
        t.update(iteration=i)
        z.append(t);write(p,z[10:])
def analyse(tags):
    original=read(old.root/'result.json')
    output={}
    for s in SEEDS:
        cases=panel(s)
        assert env.digest(cases)==read(Q/'manifest.json')['panels'][str(s)]
        all_rows=[]
        for j,tag in enumerate(tags[str(s)]):
            tasks={f:read(old.path_for(tag,f))+read(srcfile(tag,f))for f in F}
            assert all(len(z)==20 for z in tasks.values())
            trail=[]
            for i in range(20):
                health()
                # Score the current code even when the design cases failed. Selection
                # of a retained program below follows the original all-failed rule.
                src={f:z[i]['source'] for f,z in tasks.items()}
                vals,err=assess.score_draw(src,cases,env,output=Q)
                assert len(vals)==120
                trail.append(vals)
            all_rows.append(dict(tag=tag,raw=trail,
                kept={f:[max(z[:i],key=key)['iteration']for i in range(1,21)] for f,z in tasks.items()},
                failed={f:[t['design'].count(-100)for t in z]for f,z in tasks.items()}))
        totals={}
        for i in range(20):
            def saved(o):
                r=[]
                for j,f in enumerate(F):
                    a=o['kept'][f][i]-1
                    r+=o['raw'][a][j*40:j*40+40] if o['failed'][f][a]<28 else [-100.]*40
                return r
            def grid(fn):return [[fn(all_rows[3*t+m])for m in range(3)]for t in range(3)]
            kept=metrics(grid(saved))
            raw=metrics(grid(lambda o:o['raw'][i]))
            if i+1 in old.points:
                check=original[str(s)+'-set'][str(i+1)]
                assert all(abs(check[k]-kept[k])<1.e-8 for k in ('set','single_draw','fixed','gain'))
            totals[str(i+1)]={k:{m:v[m]for m in ('set','single_draw','fixed','gain','failures','failed_programs')} for k,v in [('kept',kept),('raw',raw)]}
        output[str(s)]=totals
        write(dest/f'replay-{s}.json',all_rows)
        print('verified',s,[(i,round(totals[str(i)]['kept']['set'],3))for i in (2,5,10,20)],flush=True)
    write(dest/'result.json',output)
def main():
    tags,jobs=getjobs()
    print(len(jobs),'searches, 10 new drafts each',flush=True)
    if '--check' in sys.argv:return
    dest.mkdir(exist_ok=True)
    lock(dest/'plan.json',dict(tags=tags,seeds=SEEDS,starter='simple',training_opportunities=36,
        expected_new_calls=810,study=env.digest(read(old.root/'result.json')),runner=env.digest(Path(__file__).read_text()),
        first_ten=env.digest([read(old.path_for(tag,f))for tag,f in jobs]),
        protocol='Exploratory extension of all Skill-S trajectories after inspecting H1–H10 and the separate six-text pilot. Outer skills stay frozen. New drafts H11–H20 use the previous draft, unchanged prompt, same 28 design cases per problem and seed function. No stopping on performance. Primary comparison of mean actual draft scores H20 versus H2, H10 and first versus last five, per seed on design and separately on 40 fresh cases per family. Secondary score of retained draft and set, errors and matched complete runs. No feedback from these 40 cases. Same previously used development panels. This cannot establish statistical superiority.'))
    random.Random(2057).shuffle(jobs)
    connect()
    with ThreadPoolExecutor(2)as pool:
        for i,_ in enumerate(pool.map(extend,jobs)):
            if (i+1)%9==0:print('finished',i+1,'of',len(jobs),flush=True)
    analyse(tags)
if __name__=='__main__':
    with (D/'trained20.lock').open('a')as fd:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        main()
