"""Immutable holdout, selections audited before contacting model; test outputs never affect search."""
from study import *
from assess import score_draw
from concurrent.futures import as_completed
from queue import Queue
def place(seq,reference):
    assert len(set(seq))==3 and list(reference)==anchor(reference,starts)
    # Lexicographic priority: starter anchors, then original final non-starter anchors.
    survive=[t for t in seq if t not in starts]
    choices=[v for v in itertools.permutations(seq) if all(t not in seq or v[j]==t for j,t in enumerate(starts))]
    return list(max(choices,key=lambda v:sum(a==b for a,b in zip(reference,v))))
def file(s,k):
    return HERE/'history'/str(s)/k/'g5.json'
def audit_history(s,k):
    log=read(file(s,k))
    assert len(log['members'])==18 and len(log['rounds'])==6
    old=[]
    for g,step in enumerate(log['rounds']):
        batch=log['members'][3*g:3*g+3]
        for j,c in enumerate(batch):
            assert c['id']==f's{3*g+j+1:02d}' and set(c['parents'])<=set(v['id'] for v in old)
            if g:
                op=next((u for u,l in SLOTS.items() if (k in (u,'joint') and (g,j) in l)), 'LS' if j==0 or (j==2 and g%2==0) else 'CS')
                assert op==c['operator']
                proposal_key=log['requests'][c['id']]
                assert proposal_key.split('/')[1:3]==[str(s),c['id']]
                a=request(proposal_key)['request']
                assert val(a,int(env.digest(tag0(s,c['id'])+'/propose')[:7],16),a['messages'],.45,950)
            rs=[]
            for p,tag in enumerate(c['tags']):
                ref=(tag0(s,c['id'])+'/'+('a','b')[p]) if g or p else f'fair-confirm-common/{s}/initial/{j}'
                r=record(tag)
                assert r['tag']==tag and r['signature']==env.digest([tag,c['skill'],'sequential'])
                for f in FAMILIES:
                    for h in ('1','2'):
                        suffix='/inner/'+f+'/'+h
                        req=request(tag+suffix)['request']
                        assert val(req,int(env.digest(ref+suffix)[:7],16),req['messages'],.7,2200)
                        assert ('Fixed skill:\n'+c['skill']) in req['messages'][-1]['content']
                rs.append(r)
            assert alg.member(env,rs,c['tags'],c['id'],c['skill'],c['operator'],c['parents'])==c
        old=list(prior.choose(old+batch))
        assert all(step[key]==v for key,v in team_stats(old).items())
    assert [x['skill'] for x in log['members'][:3]]==starts
    return old
def freeze():
    guard.check(False);prereg()
    by={};jobs={};trace={}
    for s in SEEDS:
        names={};ids={}
        references=anchor(texts(s,'original'),starts)
        native=texts(s,'native')
        control=read(base.R/f'cohort-{s//100*100+1}'/'frozen.json')['docs']
        assert control['set'][str(s)]==references and control['native'][str(s)]==native
        names.update(initial=starts,native=native)
        for k in ARMS:
            winners=audit_history(s,k)
            seq=[z['skill'] for z in winners]
            team=place(seq,references)
            if k=='original':assert team==references
            ids[k]=[next(z['id'] for z in winners if z['skill']==t) for t in team]
            names[k]=team
            trace[f'{s}/{k}']=sha(file(s,k))
        index={}
        for name,team in names.items():
            assert len(team)==3
            tags=[]
            for j,t in enumerate(team):
                taglist=[]
                for r in (1,2,3):
                    tag=f'{TEST}/{s}/{j}/{r}/{digest(t)[:24]}'
                    assert jobs.setdefault(tag,t)==t
                    taglist.append(tag)
                tags.append(taglist)
            index[name]=tags
        by[str(s)]=dict(texts=names,tags=index,ids=ids)
    assert len(jobs)*6<=1944
    lock=dict(train=sha(HERE/'training-lock.json'),history=trace,teams=by,jobs=list(jobs),
              code={n:sha(HERE/n) for n in ('holdout.py','analyze_rounds.py')})
    lock_json(HERE/'frozen.json',lock)
    print('Frozen',len(by),'seeds',len(jobs),'distinct test searches',len(jobs)*6,'readout requests',flush=True)
    return jobs
class Safe:
    evaluation=env.evaluation
    @staticmethod
    def execute(source,cases):
        guard.check()
        return env.execute(source,cases)
def build(tag,text):
    guard.check()
    result=env.evaluate(tag,text)
    assert result['skill']==text and result['signature']==env.digest([tag,text,'sequential'])
    for f in FAMILIES:
        for j in ('1','2'):
            key=f'{tag}/inner/{f}/{j}'
            req=request(key)['request']
            assert val(req,pairedseed(key),req['messages'],.7,2200)
            assert ('Fixed skill:\n'+text) in req['messages'][-1]['content']
    return tag,result['sources']
def launch():
    jobs=freeze()
    if sys.argv[1]=='freeze':return
    assert sys.argv[1]=='run'
    cases=panel()['cases']
    guard.check()
    rows={}
    with patch.object(env,'llm',paired),ThreadPoolExecutor(2) as ex:
        fs=[ex.submit(build,k,t) for k,t in jobs.items()]
        for i,f in enumerate(as_completed(fs),1):
            guard.check()
            tag,sources=f.result()
            scores,errors=score_draw(sources,cases,Safe,output=HERE)
            assert len(scores)==120 and np.isfinite(scores).all()
            rows[tag]=dict(scores=scores,errors=errors,code={k:digest(c) for k,c in sources.items()})
            if i%9==0 or i==len(jobs):
                write(HERE/'read-progress.json',dict(scored=i,total=len(jobs),at=time.strftime('%H:%M:%S')))
                print('Scored',i,'of',len(jobs),flush=True)
    assert set(rows)==set(jobs)
    lock_json(HERE/'scores.json',dict(rows=rows,frozen=sha(HERE/'frozen.json'),ids=[c['id'] for c in cases]))
def costs():
    ledger={};totals={};usage={}
    for line in (ROOT/'usage.jsonl').read_text().splitlines():
        if '"calls/' not in line:continue
        r=json.loads(line)
        if r['path'].split('/')[1] not in (NS,TEST,'fair-confirm-skill','fair-confirm-common','fair-confirm-native'):continue
        key=r['path'][6:-5]
        assert key not in ledger
        ledger[key]=r
    def group(keys):
        vals=[ledger[k] for k in keys]
        return dict(calls=len(vals),tokens=sum(r['input_tokens']+r['output_tokens'] for r in vals),
                    inputs=sum(r['input_tokens'] for r in vals),outputs=sum(r['output_tokens'] for r in vals))
    for ns in (NS,TEST):
        paths={f.relative_to(ROOT/'calls').as_posix()[:-5] for f in (ROOT/'calls'/ns).rglob('*.json')}
        assert paths=={t for t in ledger if t.split('/')[0]==ns}
        totals[ns]=group(paths)
    def pieces(tags):
        return [f'{t}/inner/{g}/{i}' for t in tags for g in FAMILIES for i in (1,2)]
    by=read(HERE/'frozen.json')['teams']
    assert totals[NS]['calls']<=3510 and totals[TEST]['calls']==len(read(HERE/'frozen.json')['jobs'])*6
    for arm in NAMES:
        alltrain=[];test=[]
        for s in SEEDS:
            common=[t for t in ledger if t.startswith(f'fair-confirm-common/{s}/')]
            if arm=='native':
                train=common+[t for t in ledger if t.startswith(f'fair-confirm-native/{s}/')]
            elif arm=='initial':train=common
            else:
                h=read(file(s,arm))
                train=list(h['requests'].values())+pieces([t for m in h['members'] for t in m['tags']])
                assert len(train)==231
            alltrain.extend(train)
            tags=by[str(s)]['tags'][arm]
            test.extend(pieces([t for g in tags for t in g]))
        usage[arm]=dict(train=group(alltrain),test=group(test))
    assert usage['original']['train']['calls']==1386
    lock_json(HERE/'costs.json',dict(new_physical=totals,per_method_including_shared=usage))
    print('usage',totals,flush=True)
if __name__=='__main__':
    with (HERE/'train.lock').open('a') as trained, (HERE/'readout.lock').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_NB|fcntl.LOCK_EX)
        fcntl.flock(trained,fcntl.LOCK_SH)
        launch()
        if sys.argv[1]=='run':costs()
