"""Independent diagnostic. Replace JUST the second draft for each failed first draft in the original 6 histories.
Score both second drafts directly, even if the first was kept. Standard common score cache/worker.
No effect on the main pilot's portfolios. One model response per attempted repair.
"""
from operators import *
from collections import Counter
END='Use this feedback to make a substantive improvement consistent with the fixed skill.'
FIX={
 'ER':'Repair the reported execution error. Identify its exact cause and change only the broken computation, including its corner cases. Check the interface, variable and key definitions, available actions and empty inputs. Keep the core search strategy and all valid behavior consistent with the skill. Return the complete corrected Python code.',
 'EI':'The evaluator exceeded its 12 second limit for a batch of at most eight cases. Reduce the cost while preserving the core strategy. Ensure every loop makes progress and terminates. Use bounded deterministic candidate pruning, reuse repeated calculations inside one decision, or shorten expensive optional passes. Respect the original contract. Return the complete corrected Python code.'}
NS='lace-repair-v1'
def cases():
    jobs=[]
    for s in SEEDS:
        for m in base.start(s)[1]:
            for tag in m['tags']:
                r=read(ROOT/'records'/(tag+'.json'))
                for f in FAMILIES:
                    a,b=r['trials'][f]
                    e=a['error']
                    if not e:continue
                    kind='EI' if 'TimeoutExpired' in e else 'ER'
                    req=read(ROOT/'calls'/tag/'inner'/f/'2.json')['request']
                    message=req['messages'][1]['content']
                    assert message.endswith(END) and a['source'] in message and e in message
                    assert req['model']==env.MODEL and len(req['messages'])==2
                    assert req['max_tokens']==2200 and req['temperature']==.7
                    jobs.append(dict(s=s,key=tag.split('/',1)[1]+'/'+f,kind=kind,f=f,tag=tag,
                        seed=req['seed'],original=b['source'],first=a['source'],error=e,
                        system=req['messages'][0]['content'],prompt=message[:-len(END)]+FIX[kind]))
    assert Counter(q['kind'] for q in jobs)==dict(ER=11,EI=9)
    return jobs
def run():
    jobs=cases()
    lock_json(OUT/'repair-plan.json',dict(sha=sha(__file__),jobs=digest(jobs),n=len(jobs),count=648))
    if sys.argv[1]=='check':return
    assert sys.argv[1]=='run'
    rows=[]
    # One attempt each, independent of what happened in the main trial.
    for j,q in enumerate(jobs):
        tag=NS+'/'+q['key']+'/inner/'+q['f']+'/2'
        health()
        source=base.raw(tag,q['prompt'],system=q['system'],seed=q['seed'],temperature=.7,max_tokens=2200)
        rec={k:q[k] for k in ('s','key','kind','f','seed','error')}
        rec['first']=digest(q['first'])
        both=[('generic',q['original']),('targeted',source)]
        for label,code in both[::(-1 if j%2 else 1)]:
            rec[label]=dict(code=digest(code))
            for split in ('design','selection'):
                disk()
                result=env.scored(code,split,q['f'])
                sc=result['scores']
                if label=='generic' and split=='design':
                    assert sc==read(ROOT/'records'/(q['tag']+'.json'))['trials'][q['f']][1]['design']
                rec[label][split]=dict(valid=all(a!=-100 for a in sc),scores=sc,fail=sum(a==-100 for a in sc))
            rec[label]['both']=all(rec[label][k]['valid'] for k in ('design','selection'))
        rows.append(rec)
        print('repairs',j+1,len(jobs),q['kind'],rec['generic']['both'],rec['targeted']['both'],flush=True)
    totals={}
    for kind in FIX:
        batch=[r for r in rows if r['kind']==kind]
        def stats(r,k):return r[k]['both'] if v=='both' else r[k][v]['valid']
        totals[kind]={}
        for v in ['design','selection','both']:
            pairs=[(stats(r,'generic'),stats(r,'targeted')) for r in batch]
            totals[kind][v]=dict(n=len(pairs),generic=sum(a for a,b in pairs),targeted=sum(b for a,b in pairs),
                    helped=sum(b and not a for a,b in pairs),hurt=sum(a and not b for a,b in pairs))
    calls=[json.loads(l) for l in (ROOT/'usage.jsonl').read_text().splitlines() if '"calls/'+NS+'/' in l]
    assert len(calls)==len(jobs)==len(set(t['path'] for t in calls))
    lock_json(OUT/'repair-results.json',dict(rows=rows,totals=totals,calls=len(calls),tokens=sum(t['input_tokens']+t['output_tokens'] for t in calls)))
    print(totals)
if __name__=='__main__':
    with (OUT/'repair.lock').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run()
