"""Sensitivity analysis after first comparison. Fix every shared member in its original final slot.
Place a replacement in the vacated slot. Every set now uses each seed slot exactly once per draw.
Use one frozen rule for the 5 swaps + skip + original and the 2 reference controls.
"""
from evaluate import *
from metrics import summarize,contrast,means
NS='lace-slots-v1'
MAIN=['original','skip','initial','native']+['swap_'+o for o in OPS]
def prepare():
    p=read(OUT/'frozen.json')
    by={};jobs={}
    for s,q in p['teams'].items():
        docs=read(base.R/f'cohort-{int(s)//100*100+1}'/'frozen.json')['docs']
        anchor={t:j for j,t in enumerate(docs['set'][s])}
        by[s]={}
        for k in MAIN:
            texts=[q['texts'][m] for m in q['arms'][k]]
            if k in ['native','initial']:
                assigned=[0,1,2]
            else:
                free=iter(sorted(set(range(3))-{anchor[t] for t in texts if t in anchor}))
                assigned=[anchor[t] if t in anchor else next(free) for t in texts]
            assert sorted(assigned)==[0,1,2]
            by[s][k]=[]
            for j,t in zip(assigned,texts):
                h=digest(t)[:24]
                tags=p['jobs'][s+'/'+h]
                if tags[0].split('/')[2]!=str(j):
                    tags=[f'{NS}/{s}/{j}/{r}/{h}' for r in (1,2,3)]
                    for u in tags:jobs[u]=t
                assert all(u.split('/')[2]==str(j) for u in tags)
                by[s][k].append(tags)
    assert len(jobs)==15 and p['calls']+72+6*len(jobs)<=324
    lock_json(OUT/'slot-plan.json',dict(original=sha(OUT/'frozen.json'),code=sha(__file__),panels=sha(OUT/'panels.json'),jobs=list(jobs),tags=by))
    return by,jobs
def slotmodel(tag,*args,**kw):
    disk()
    p=tag.split('/')
    assert p[0]==NS and p[2] in ('0','1','2') and p[5]=='inner'
    seed=int(env.digest([TEMP,*p[1:4],*p[-2:]])[:7],16)
    return base.raw(tag,*args,seed=seed,**kw)
def run():
    by,jobs=prepare()
    if sys.argv[1]=='lock':return
    assert sys.argv[1]=='run' and read(OUT/'limit-results.json')['calls']<=72
    extra={};rows=read(OUT/'scores.json')['rows']
    with patch.object(env,'llm',slotmodel):
        for n,(tag,t) in enumerate(jobs.items(),1):
            health()
            env.evaluate(tag,t)
            r=record(tag,t,True)
            scores,fail=score_draw(r['sources'],panels()['cases'],Server,output=OUT)
            extra[tag]=dict(scores=scores,failed=fail,code={k:digest(v) for k,v in r['sources'].items()})
            print('paired slots',n,len(jobs),flush=True)
    rows.update(extra)
    ledger=[json.loads(l) for l in (ROOT/'usage.jsonl').read_text().splitlines() if '"calls/'+NS+'/' in l]
    assert len(ledger)==90
    store=dict(calls=len(ledger),tokens=sum(t['input_tokens']+t['output_tokens'] for t in ledger),extra=extra)
    for label,cases in [('both',range(48)),('a',[i for i in range(48) if i%16<8]),('b',[i for i in range(48) if i%16>=8])]:
        values={s:{k:summarize([[rows[t] for t in tags] for tags in v],cases) for k,v in q.items()} for s,q in by.items()}
        comp={k+'-'+j:contrast(values,k,j) for k in MAIN for j in ('original','skip','native') if k!=j}
        avg={k:means([v[k] for v in values.values()]) for k in MAIN}
        store[label]=dict(means=avg,by_seed=values,contrasts=comp)
        print(label,{k:[round(v[t],4) for t in ('U','within','redraw','absolute')] for k,v in avg.items()})
    lock_json(OUT/'slots.json',store)
if __name__=='__main__':
    with (OUT/'slots.lock').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run()
