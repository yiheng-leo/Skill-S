"""Exploratory matched one-step rescue. Frozen original drafts, no training updates."""
from inner import *
from collections import Counter
from itertools import product
from statistics import fmean as avg
from concurrent.futures import as_completed
from assess import write
C=D/'revision-context'
cond=('original','role','history','both')
reps=(1,2)
goal={
'tsp':'You are designing a reusable constructive heuristic for the Traveling Salesperson Problem (TSP). The evaluator repeatedly calls your function to choose one next city, closes the tour and measures the total distance. Shorter tours are better.',
'cvrp':'You are designing a reusable constructive heuristic for the Capacitated Vehicle Routing Problem (CVRP). The evaluator repeatedly calls your function to choose the next customer or a depot return, reloads at the depot and measures total distance across all routes. Capacity must be respected. Shorter total distance is better.',
'bp':'You are designing a reusable constructive heuristic for online bin packing. The evaluator uses your scores to place one item at a time, without seeing future items, and counts bins at the end. Fewer bins are better.'}
ending='Your job is to improve the Python decision rule across many instances of this problem. The design scores measure its performance relative to a reference rule. Higher scores are better. Return the Python function.'
suffix='Use this feedback to make a substantive improvement consistent with the fixed skill.'
def prepare():
    jobs={}
    for f in sorted((D/'pilot').glob('*/*/*.json')):
        _,s,a,fn=f.relative_to(D).parts
        family=f.stem
        z=read(f)
        assert len(z)==20
        for i in range(1,19):
            b=max(z[:i],key=key);r=z[i]
            if -100 in b['design']or -100 in r['design']or st.mean(b['design'])-st.mean(r['design'])<1:continue
            uid=f'{s}/{a}/{family}'
            assert z[i]['kept']==b['kept'] and b['kept']<=i
            jobs[uid]=(family,a,i+1,r,b)
            break
    assert len(jobs)==60
    return jobs
def message(case,k):
    f,a,_,r,b=case
    p=prompt(skills[a],f,r)
    assert p.endswith(suffix)
    if k in ('role','both'):
        p=goal[f]+' '+ending+'\n'+p
    if k in ('history','both'):
        info=('Earlier program with the highest design score before this draft:\n'+b['source']+
            '\nEarlier program mean design score: '+str(round(st.mean(b['design']),3))+
            '. Prior program mean design score: '+str(round(st.mean(r['design']),3))+
            '. Both means are on the same 28 design cases.\n')
        p=p[:-len(suffix)]+info+suffix
    return p
def cell_path(uid,j,k):return C/'cells'/uid/f'{j}-{k}.json'
def evaluate(uid,j,k,case):
    f,a,n,r,b=case
    out=cell_path(uid,j,k)
    if out.is_file():return
    p=message(case,k)
    seed=int(env.digest(['revision-context-v1',uid,j])[:7],16)
    health()
    code=env.strip_fence(call(f'context/{uid}/{j}/{k}',p,seed))
    scores={}
    for split,size in [('design',28),('selection',12)]:
        health()
        vals=env.scored(code,split,f)['scores']
        assert len(vals)==size
        scores[split]=vals
    write(out,dict(history=uid,draft=n,condition=k,rep=j,seed=seed,request=env.digest(p),exact_earlier=code.strip()==b['source'].strip(),exact_last=code.strip()==r['source'].strip(),**scores))
def paired_block(t):
    uid,j,case=t
    keys=list(cond)
    random.Random(env.digest([uid,'order',j])).shuffle(keys)
    for k in keys:evaluate(uid,j,k,case)
def run():
    jobs=prepare()
    for uid,c in jobs.items():
        expected=read(D/f'requests/pilot/{uid}/{c[2]+1}.json')['request']
        assert expected['messages'][1]['content']==message(c,'original')
    print('Verified original requests',len(jobs),'by problem',Counter(c[0]for c in jobs.values()),flush=True)
    if '--check' in sys.argv:return
    C.mkdir(exist_ok=True)
    plan=dict(note='Secondary diagnostic chosen after examining the fixed-skill search logs. Tests whether supplying named task and revision role, or earlier code and mean score context, improves recovery at the next step. No optimizer or prompt updates during the run. No claim about underlying model understanding. Each condition gets two new independent requests for each eligible history. Same requested seed within each quartet, randomly interleaved conditions, no use of archived outcomes as controls. Costs by condition recorded. More tokens in intervention prompts. No looking at earlier selection scores until after new calls. Unit is a fixed search history and five source seed blocks are reused. Report all four arms, raw averages, failures, selection and recovery rates. Primary measure for each arm is the fraction of new drafts reaching or exceeding the best previous draft on 28 design cases with no failure. Secondary comparisons use 12 distinct cases, scored separately for every draft. Agent only sees design scores. No cases from the new outer test panels used. Prior screening by drop can cause regression toward the mean. Compare to matched original rather than attributing any recovery by itself to intervention.',
              arms=cond,reps=reps,expected=480,seed_scheme='revision-context-v1',
              eligibility='first H2–H19 with a complete program at least 1 point below the previous best complete draft, one per original chain',
              histories={u:dict(draft=j[2],best=j[4]['kept'],fingerprint=env.digest(j))for u,j in jobs.items()},
              source_hash=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),fixed_inner=read(D/'inner-design.json')['runner'])
    lock(C/'plan.json',json.loads(json.dumps(plan)))
    connect()
    order=[(uid,j,case)for uid,case in jobs.items()for j in reps]
    random.Random(146009).shuffle(order)
    with ThreadPoolExecutor(2)as pool:
        todo=[pool.submit(paired_block,t)for t in order]
        for i,fut in enumerate(as_completed(todo),1):
            fut.result()
            if i%10==0:print('quartets completed',i,'of',len(order),flush=True)
    for uid,case in jobs.items():
        f,a,n,r,b=case
        health()
        prior=env.scored(r['source'],'selection',f)['scores']
        win=env.scored(b['source'],'selection',f)['scores']
        assert win==r['selection']
        write(C/'prior'/(uid+'.json'),dict(current=prior,best=win))
    lock(C/'finished.json',dict(histories=len(jobs),calls=len(order)*4))
if __name__=='__main__':
    with (D/'revision-context.lock').open('a')as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB);run()
