"""Holdout evaluation after selection. 'run' mode alone may request missing independent implementations."""
from select_teams import *
from assess import score_draw
from concurrent.futures import ThreadPoolExecutor
def model(tag,*args,**kw):
    disk()
    p=tag.split('/')
    assert p[0]==NAME+'-read' and len(p)==8 and p[5]=='inner' and p[2]=='2' and 'seed' not in kw
    seed=int(env.digest([TEMP,*p[1:4],*p[-2:]])[:7],16)
    return base.raw(tag,*args,seed=seed,**kw)
def record(tag,text,check=False):
    path=ROOT/'records'/(tag+'.json')
    r=read(path)
    assert r['signature']==env.digest([tag,text,'sequential']) and r['skill']==text and r['tag']==tag
    if check:
        for f in FAMILIES:
            for it in ('1','2'):
                req=read(ROOT/'calls'/tag/'inner'/f/(it+'.json'))['request']
                expect=int(env.digest([TEMP,*tag.split('/')[1:4],f,it])[:7],16)
                assert req['seed']==expect and req['model']==env.MODEL and req['temperature']==.7 and req['max_tokens']==2200
                assert text in req['messages'][-1]['content']
    return r
class Server:
    evaluation=env.evaluation
    t=0
    @staticmethod
    def execute(code,items):
        disk()
        if time.monotonic()-Server.t>25:
            health()
            Server.t=time.monotonic()
        return env.execute(code,items)
def team_jobs(plan):
    table={}
    for s,q in plan['teams'].items():
        for mid,ts in q['train'].items():
            for t in ts:table[t]=(q['texts'][mid],False)
    for key,tags in plan['jobs'].items():
        s,h=key.split('/')
        texts=set(t for t in plan['teams'][s]['texts'].values() if digest(t)[:24]==h)
        assert len(texts)==1
        for t in tags:table[t]=(next(iter(texts)),True)
    return table
def ledger(p):
    disk()
    paths={str(f.relative_to(ROOT)) for name in [NAME,NAME+'-read'] for f in (ROOT/'calls'/name).rglob('*.json')}
    rows=[json.loads(l) for l in (ROOT/'usage.jsonl').read_text().splitlines() if '"calls/'+NAME+'/' in l or '"calls/'+NAME+'-read/' in l]
    assert len(rows)==len(paths)==390+p['calls'] and set(v['path'] for v in rows)==paths
    def kind(v):return 'readout' if NAME+'-read/' in v['path'] else 'proposal' if v['path'].endswith('propose.json') else 'implementation'
    ledger={}
    for group in ('proposal','implementation','readout','total',*OPS):
        b=[v for v in rows if group=='total' or kind(v)==group or '/'+group+'/' in v['path']]
        ledger[group]=dict(calls=len(b),tokens=sum(v['input_tokens']+v['output_tokens'] for v in b))
    assert all(ledger[o]['calls']==78 for o in OPS)
    lock_json(OUT/'costs.json',ledger)
    print(ledger,flush=True)
def run():
    plan=freeze()
    bank=team_jobs(plan)
    panel=panels()['cases']
    tasks=[t for t in bank if t.startswith(NAME+'-read/')]
    assert len(tasks)*6==plan['calls']<=324
    print('arms, program bundles, new bundles:',len(plan['arms']),len(bank),len(tasks),flush=True)
    results={}
    def fill():
        with patch.object(env,'llm',model):
            for i,t in enumerate(tasks,1):
                health()
                env.evaluate(t,bank[t][0])
                print('Extra readout',i,len(tasks),flush=True)
    with ThreadPoolExecutor(1) as ex:
        future=ex.submit(fill)
        existing=[t for t in bank if t not in tasks]
        for i,t in enumerate(existing+tasks,1):
            disk()
            if t in tasks or future.done():future.result()
            r=record(t,*bank[t])
            scores,failed=score_draw(r['sources'],panel,Server,output=OUT)
            assert len(scores)==48 and np.isfinite(scores).all()
            results[t]=dict(scores=scores,failed=failed,code={k:digest(v) for k,v in r['sources'].items()})
            if i%25==0:print('scored',i,'of',len(bank),flush=True)
        future.result()
    ledger(plan)
    lock_json(OUT/'scores.json',dict(lock=sha(OUT/'frozen.json'),rows=results,order=[v['id'] for v in panel]))
if __name__=='__main__':
    assert sys.argv[1]=='run'
    with (OUT/'readout.lock').open('a') as fh:
        fcntl.flock(fh,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run()
