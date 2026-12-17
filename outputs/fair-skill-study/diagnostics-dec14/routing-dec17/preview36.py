"""An early seed-1 checkpoint requested during training. Use a separate test panel and role seeds."""
from readout20 import *
from native20 import Router
import capacity
from audit import check_impl
BASE=ROOT/'preview36'
REVIEW_KEY='routing-h20-separate-early-readout-91801-n36-v1'
TRIAL=[x for x in c.assess.make_panel(env.benchmarks,panel_key=REVIEW_KEY)if x['family']in F]
def input_check():
    cells=Counter((x['family'],x['group'],x['size'])for x in TRIAL)
    assert len(TRIAL)==80 and len(cells)==8 and set(cells.values())=={10}
    def token(z):return digest((z['coordinates'],z.get('demands'),z.get('capacity')))
    screen={token(z)for row in CASES.values()for xs in row.values()for z in xs}
    assert len(screen)==160 and len({token(z)for z in TRIAL}-screen)==80
    seal(BASE/'test-panel.json',TRIAL)
    seal(BASE/'scope.json',dict(seed=SEEDS[0],starts=list(STARTS),n=36,inner=20,outer=3,native_epochs=4,
              design=digest(SPLITS),preview=digest(TRIAL),final=digest(TEST),key=REVIEW_KEY,repeat_offset=3600,
              rule='Observer only. Never train from this readout or pool with the later 189 panel.'))
def early_panel_only():
    # Local to the separate preview process. The training and final readout keep the original signed panel.
    assert __name__=='__main__'
    input_check()
    for fam in F:
        CASES['test'][fam]=[z for z in TRIAL if z['family']==fam]
        REFERENCES['test'][fam]=[env.evaluation.reference_cost(z) for z in CASES['test'][fam]]
class Preview(Study):
    def __init__(self,starter):
        self.seed=SEEDS[0];self.start=starter;self.p=BASE/starter
        self.db=Cache(self.p/'records.db')
        self.gw=None
def available(s):
    counts=[]
    for slot in range(3):
        folder=s.p/'opt'/str(slot)/'native'
        hp=folder/'history.json'
        h=read(hp)if hp.exists()else []
        n=sum((folder/'slow_update'/f'epoch_{e:02d}'/'slow_result.json').exists()for e in range(2,5))
        counts.append((min(8,len(h)),n))
    sets=sum((s.p/'set'/f'g{j:03d}.json').exists()for j in range(4))
    return sets,counts,sets==4 and all(pair==(8,3) for pair in counts)
def native_chain(s,slot,q=4):
    # Reconstruct the native best document at the end of epoch q. No later proposal may enter.
    folder=s.p/'opt'/str(slot)
    native=folder/'native'
    adapter=Router.__new__(Router)
    adapter.book={};adapter.s=s
    for file in (folder/'members').glob('*.json'):
        info=read(file)
        if info.get('over') or pos(info['stage'],slot)<q*9:
            adapter.book[info['skill']]=info
    initial=START[s.start]
    steps=read(native/'history.json')
    assert len(steps)>=2*q
    prev=adapter.lookup(initial)
    assert prev is not None
    name=initial;tag=prev['cache_tag']
    best=fmean(prev['selection'])
    history=[dict(stage='initial',tag=tag,proposed_tag=tag,skill=initial)]
    def note(stage,action,p):
        nonlocal tag,name,best
        doc=p.read_text()if p.exists()else None
        cand=adapter.lookup(doc)if doc else None
        if action in ('accept','accept_new_best','reject'):
            assert cand is not None,(slot,stage,action)
            score=fmean(cand['selection'])
            if action=='reject':assert score<=best+1e-8,(slot,stage,score,best)
            elif action=='accept_new_best':
                assert score>=best-1e-8
                best=score;name=doc;tag=cand['cache_tag']
            else:raise AssertionError('Unexpected acceptance without a new best')
        history.append(dict(stage=stage,tag=tag,skill=name,proposed_tag=cand['cache_tag']if cand else None,action=action))
    for i,row in enumerate(steps[:2*q],1):
        assert row['step']==i
        note('fast-'+str(i),row['action'],native/'steps'/f'step_{i:04d}'/'candidate_skill.md')
        if i>=4 and i%2==0:
            path=native/'slow_update'/f'epoch_{i//2:02d}'
            gate=read(path/'slow_result.json')
            note('slow-'+str(i//2),gate.get('action','skip'),path/'candidate_skill.md')
    assert len(history)==3*q
    assert all(pos(z['stage'],slot)==i*3+slot for i,z in enumerate(history))
    if len(steps)==2*q and (native/'best_skill.md').exists() and not (native/'steps'/f'step_{2*q+1:04d}').exists():
        assert name==(native/'best_skill.md').read_text()
    return history
def extract(s):
    sets,counts,ready=available(s)
    assert ready,(s.start,sets,counts)
    histories=[native_chain(s,v)for v in range(3)]
    tr=rows(s,'set',4)
    alt=dict(tags=[e['proposed_tag'] for row in zip(*histories)for e in row],docs=[chain[-1]['skill']for chain in histories])
    assert tr['tags'][:3]==alt['tags'][:3]
    budgets={};docs={};tags={}
    for m,data in zip(METHODS,[tr,alt]):
        budgets[m]=cost_series(s,m,4,info=data)[-1]
        assert budgets[m]['opportunities']==36
        docs[m]=data['docs']
        tags[m]=data['tags']
    refs={};jobs={}
    for m in METHODS:
        occ=Counter();refs[m]=[]
        for text in docs[m]:
            ids=[]
            for j in range(3600+occ[text]*3,3603+occ[text]*3):
                t=s.tag(j,text,'readout')
                assert jobs.setdefault(t,[j,text])==[j,text]
                ids.append(t)
            refs[m].append(ids)
            occ[text]+=1
        assert len(set(sum(refs[m],[])))==9
    plan=dict(seed=s.seed,start=s.start,docs=docs,training=budgets,tags=tags,refs=refs,jobs=jobs,panel=digest(TRIAL))
    dest=BASE/s.start/'freeze.json'
    if not dest.exists():return seal(dest,plan)
    old=read(dest)
    assert {k:v for k,v in old.items()if k!='training'}=={k:v for k,v in plan.items()if k!='training'}
    reconcile(s,old,False)
    return old
def reconcile(s,initial,commit):
    # The native trainer may write meta feedback after serializing the slow gate's disposition.
    # This never changes the accepted documents. Retain the signed snapshot and add late receipts explicitly.
    fresh={};late=[]
    when=(BASE/s.start/'freeze.json').stat().st_mtime
    for m in METHODS:
        fresh[m]=cost_series(s,m,4,dict(tags=initial['tags'][m]))[-1]
    old=initial['training']
    assert old['set']==fresh['set']
    for path,ip,out,ts,finish in s.db.conn().execute("select path,ip,op,at,finish from api where kind='operator' and path like 'ops/opt/%' and at>? order by at",(when,)):
        k=path.split('/')
        if pos(k[3],int(k[2]))>=36:continue
        assert k[3]=='slow-4' and k[4].startswith('meta_skill-'),path
        late.append(dict(call=path,prompt=ip,completion=out,seconds_after_freeze=round(ts-when,3),length=int(finish=='length')))
    adjusted=old['opt'].copy()
    for v in late:
        adjusted['writer_calls']+=1
        adjusted['writer_in']+=v['prompt']
        adjusted['writer_out']+=v['completion']
        adjusted['writer_length']+=v['length']
        adjusted['tokens']+=v['prompt']+v['completion']
    assert adjusted==fresh['opt'],(adjusted,fresh['opt'])
    if commit:
        for j in range(3):
            # All calls belonging to this epoch must already be finished.
            assert (s.p/'opt'/str(j)/'native'/'steps'/'step_0009').exists()
        seal(BASE/s.start/'verified-cost.json',dict(checkpoint=digest(initial),extra_receipts=late,training=fresh))
    return fresh
def score(frozen,actual,m):
    t=frozen['refs'][m]
    groups=[[[actual[z]['results'][f]['scores']for f in F]for z in ids]for ids in t]
    valid=[[[actual[z]['selection'][k::2]for k in range(2)]for z in ids]for ids in t]
    return {str(p):measures(np.asarray(groups),np.asarray(valid),p)for p in (-100,0)}
def go(a,paid=True):
    assert a in STARTS
    input_check()
    tr=Study(SEEDS[0],a)
    frozen=extract(tr)
    s=Preview(a)
    early_panel_only()
    if paid:s.enable()
    order=sorted(frozen['jobs'])
    random.Random(SEEDS[0]+36).shuffle(order)
    def task(t):
        j,text=frozen['jobs'][t]
        r=s.impl(j,text,'test','readout')if paid else s.get(t)
        assert r['skill']==text and r['tag']==t and j>=3600
        return t,evaluate_test(s,r)
    if paid:
        with ThreadPoolExecutor(3)as pool:actual=dict(pool.map(task,order))
    else:actual=dict(map(task,order))
    for tag in actual:check_impl(s,tag,replay=True)
    assert len(actual)*40==s.db.one("select count(*)from api")[0]
    scores={m:score(frozen,actual,m)for m in METHODS}
    payload=dict(results=actual,stamp=digest(frozen))
    seal(s.p/'readout.json',payload)
    assert frozen==extract(tr)
    report=dict(scores=scores,training=reconcile(tr,frozen,True),test={m:testcost(s,m)for m in METHODS},paid=costs(s),
        verify=digest(payload),source='Seed 1 only. Independent 36-opportunity preview panel, excluded from every optimizer and final 80 cases.')
    seal(s.p/'results.json',report)
    print('EARLY36',a,{m:round(scores[m]['-100']['all']['set'],4) for m in METHODS})
def confirm(s):
    frozen=read(BASE/s.start/'freeze.json')
    for m in METHODS:
        whole=rows(s,m,21)
        assert whole['tags'][:36]==frozen['tags'][m]
        assert read(BASE/s.start/'verified-cost.json')['training'][m]==cost_series(s,m,21,whole)[3]
        for j,k in enumerate(whole['teams'][3]):
            assert k['skill']==s.get(k['tags'][0])['skill']
            if m=='opt':
                # A blank placeholder can be part of the native skill file.
                from native20 import nb
                assert frozen['docs'][m][j]in (k['skill'],nb.inject_empty_slow_update_field(k['skill']))
            else:assert frozen['docs'][m][j]==k['skill']
    print('Early checkpoint verified against completed training',s.start)
if __name__=='__main__':
    if sys.argv[1]=='check':
        input_check()
        for a in STARTS:
            s=Study(SEEDS[0],a)
            print(a,available(s))
            for i,(n,sl)in enumerate(available(s)[1]):
                q=min(n//2,sl+1)
                if q:print(i,q,len(native_chain(s,i,q)))
    elif sys.argv[1]=='confirm':
        for a in STARTS:confirm(Study(SEEDS[0],a))
    elif sys.argv[1]=='checkpoint':
        os.nice(10);capacity.apply()
        from backend import _lock_file
        a=sys.argv[2];s=Study(SEEDS[0],a)
        input_check()
        with _lock_file(BASE/(a+'.lock')):
            while True:
                guard()
                try:ready=available(s)[-1]
                except json.JSONDecodeError:ready=False
                if ready:break
                time.sleep(12)
            print('All 36 training slots present for both methods',a,time.ctime(),flush=True)
            go(a)
    elif sys.argv[1] in ('go','audit'):
        if sys.argv[1]=='go':
            os.nice(10);capacity.apply()
        go(sys.argv[2],paid=sys.argv[1]=='go')
    else:raise SystemExit('Expected check, go, audit or confirm')
