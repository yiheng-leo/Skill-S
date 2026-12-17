"""Check whether starter diagnostics generalize to the learned texts at the original budget.
No changes to the primary comparisons or their readout. All frozen texts are eligible.
"""
from outer import *
from outer_summary import metrics
base=Q/'scores'
root=D/'learned'
arms=['set','opt']
points=[1,2,5,10]
def names(s,a):
    l=f'{s}-simple-36-3-{a}.json'
    docs=read(FOLDER/l); r=read(base/l);assert r['hash']==env.digest(docs)
    ids=[]
    for j,obj in enumerate(r['rows']):
        x=read(D/(obj['tag']+'.json'))
        assert x['skill']==docs[j//3] and x['tag']==obj['tag']
        assert x['tag']==f'impl/readout/{s}/{j:03d}/'+env.digest(x['skill'])[:24]
        ids.append(obj['tag'])
    return ids
def path_for(tag,f):return root/tag/(f+'.json')
def extend(job):
    tag,f=job
    p=path_for(tag,f)
    health()
    r=read(D/(tag+'.json'));_,_,s,j,uid=tag.split('/')
    drafts=read(p) if p.exists() else r['trials'][f]
    assert drafts[:2]==r['trials'][f]
    for n in range(len(drafts)+1,11):
        h=one(r['skill'],f,f'depth/{s}/{j}/{uid}/{f}/{n}',evalseed(int(s),'readout',int(j),f,n),drafts[-1])
        h['iteration']=n;drafts.append(h);write(p,drafts)
def gather(s,arm,tags):
    output={}
    hold=panel(s)
    assert env.digest(hold)==read(Q/'manifest.json')['panels'][str(s)]
    plain=read(base/f'{s}-simple-36-3-{arm}.json')
    all_results={}
    for j,tag in enumerate(tags):
        xs={f:read(path_for(tag,f))for f in F}
        for n in points:
            winners={f:max(xs[f][:n],key=key)for f in F}
            src={f:v['source'] if any(x>-100 for x in v['design']) else '' for f,v in winners.items()}
            health()
            scores,errors=assess.score_draw(src,hold,env,output=Q)
            if n==2:assert scores==plain['rows'][j]['scores']
            all_results[j,n]=dict(scores=scores,choices={f:v['iteration'] for f,v in winners.items()})
    for n in points:
        r=metrics([[all_results[i*3+j,n]['scores']for j in range(3)]for i in range(3)])
        r['changes']=sum(x>2 for j in range(9) for x in all_results[j,n]['choices'].values())
        output[n]=r
    return output
def run():
    root.mkdir(exist_ok=True);health()
    lock(root/'plan.json',dict(seeds=list(SEEDS),methods=arms,prefixes=points,runner=env.digest(Path(__file__).read_text()),manifest=stamp(),
        note='Development follow-up registered after starter-depth results and before full baseline readout. Extend every two-draft readout of all 36-slot Skill-S and SkillOpt finalists on the simple starter and all three paired seeds to 10 drafts. Use all three independent implementations in each of three slots per method. No extra skill search. Prioritize same 28 design scores and validity. Compare 10 vs 2 on original fresh panel. Secondary 1 and 5, cross-draw gain, failures and single-draw performance. Follow-up may have a later service window. Reuse identical evaluations. Never feed the panel into prompts, skill search, or heuristic selection.'))
    while not (Q/'finished-simple-36-3.json').exists():
        time.sleep(200);health()
        with (D/'outer.lock').open('r')as f:
            try:fcntl.flock(f,fcntl.LOCK_SH|fcntl.LOCK_NB)
            except BlockingIOError:continue
            if not (Q/'finished-simple-36-3.json').exists():raise RuntimeError('Outer batch paused')
    pairs={(s,a):names(s,a)for s,a in itertools.product(SEEDS,arms)}
    jobs=sorted(set((t,f)for ts in pairs.values()for t in ts for f in F))
    random.Random(111).shuffle(jobs)
    lock(root/'manifest.json',dict(pairs={str(k):v for k,v in pairs.items()},expected=len(jobs)*8))
    connect()
    with ThreadPoolExecutor(2)as pool:
        for i,_ in enumerate(pool.map(extend,jobs)):
            if i%18==17:print('completed',i+1,'of',len(jobs),flush=True)
    out={}
    for (s,a),tags in pairs.items():
        out[f'{s}-{a}']=v=gather(s,a,tags)
        print(s,a,'by depth',[(k,round(x['set'],3),round(x['held_gain'],3))for k,x in v.items()],flush=True)
    write(root/'result.json',out)
if __name__=='__main__':
    with (D/'learned.lock').open('a') as h:
        fcntl.flock(h,fcntl.LOCK_EX|fcntl.LOCK_NB);run()

