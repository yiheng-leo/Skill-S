"""Select without opening any test scores. Plan is locked before generating readouts."""
from operators import *
from collections import Counter
from itertools import combinations
from replicate_hybrid import cases_in,fingerprint
from assess import make_panel
from confirm_run import anchor
from functools import lru_cache
def distinct(pool):
    cache={}
    for m in pool:cache.setdefault(m['skill'],m)
    return list(cache.values())
def rankteam(pool):
    p=distinct(pool)
    r=ranks(prior.data(p).mean(1))
    def key(t):
        a,b,c=prior.rank(tuple(p[i] for i in t))
        return a,-float(r[list(t)].min(0).mean()),b,c
    return [p[i] for i in max(combinations(range(len(p)),3),key=key)]
def panels():
    file=OUT/'panels.json'
    if file.exists():return read(file)
    prev=set()
    for folder,dirs,files in os.walk(ROOT.parent):
        dirs[:]=[n for n in dirs if n not in ('calls','scores','program-scores','records','logs','locks','__pycache__',NAME,'.git','node_modules')]
        for f in files:
            if f in ('instances.json','panel.json','panels.json','cases.json','locked.json'):
                prev.update(fingerprint(c) for c in cases_in(read(Path(folder)/f)) if 'items' in c or 'coordinates' in c)
    keys=set();part=[]
    for letter in 'ab':
        panel=make_panel(env.benchmarks,panel_key='LACE-Skill-S-20261213-v1-'+letter)
        now=[dict(v,id=v['id'].replace('confirm-','lace-'+letter+'-')) for k,v in enumerate(panel) if k%40<8]
        assert len(now)==24 and set(Counter((v['family'],v['size'],v['group']) for v in now).values())=={2}
        keys.update(map(fingerprint,now))
        part.append(now)
    assert len(keys)==48 and len(prev)>=2496 and not keys & prev
    data=dict(checked=len(prev),cases=[v for f in FAMILIES for p in part for v in p if v['family']==f])
    lock_json(file,data)
    return data
def groups():
    return dict(
        control=['original','initial','native'],
        swaps=['skip','parents']+['swap_'+o for o in OPS],
        balanced=['mix_'+'_'.join(k) for k in combinations(OPS,3)],
        drops=['full']+['drop_'+o for o in OPS]+['replace_'+o for o in OPS],
        rank=['rank_original','rank_full']+['rank_'+'_'.join(k) for k in combinations(OPS,3)])
def trials(s):
    return {o:read(OUT/'trials'/f'{s}-{o}.json') for o in OPS}
def select(s,cs):
    old,m=base.start(s)
    orig=old+m[-3:]
    p=old+m[-3:-1]
    full=old+list(cs.values())
    arms=dict(initial=m[:3],parents=old,original=prior.choose(orig),skip=prior.choose(p),full=prior.choose(full),
              rank_original=rankteam(orig),rank_full=rankteam(full))
    if prior.choose(orig)!=tuple(base.group(m,base.state(s)['rounds'][-1]['retained'])):raise AssertionError
    for o in OPS:
        z=old+[cs[t] for t in OPS if t!=o]
        arms['drop_'+o]=prior.choose(z)
        arms['replace_'+o]=prior.choose(z+[m[-1]])
        arms['swap_'+o]=prior.choose(p+[cs[o]])
        # Direct sensitivity irrespective of admission. Fallback for repeated text changes nothing.
        if cs[o]['skill'] in [v['skill'] for v in old]:
            arms['force_'+o]=old
        else:
            arms['force_'+o]=max((list(t)+[cs[o]] for t in combinations(old,2)),key=prior.rank)
    for ops in combinations(OPS,3):
        pool=old+[cs[t] for t in ops]
        arms['mix_'+'_'.join(ops)]=prior.choose(pool)
        arms['rank_'+'_'.join(ops)]=rankteam(pool)
    pack={v['id']:v for v in m+list(cs.values())}
    arms={k:[v['id'] for v in team] for k,team in arms.items()}
    cohort=base.R/f'cohort-{s//100*100+1}'
    native=read(cohort/'frozen.json')['docs']['native'][str(s)]
    arms['native']=['chain'+str(i) for i in range(3)]
    texts={k:v['skill'] for k,v in pack.items()}
    texts.update(zip(arms['native'],native))
    assert set(arms)==set(sum(groups().values(),[]))|{'force_'+o for o in OPS}
    assert all(len(v)==3 for v in arms.values())
    docs=read(cohort/'frozen.json')['docs']
    assert anchor([texts[i] for i in arms['original']],docs['initial'][str(s)])==docs['set'][str(s)]
    for k in ('initial','native'):
        assert [texts[i] for i in arms[k]]==docs[k][str(s)]
    return dict(arms=arms,texts=texts,train={mid:m['tags'] for mid,m in pack.items() if mid in set(sum(arms.values(),[]))|set(OPS)|{u['id'] for u in orig}})
TEMP='fair-confirm-readout'
def gettags(s,q):
    # Give each text a single canonical program bundle per history, reusing old test draws
    # if they already used the matching seed. Direct readout controls stay in their original slots.
    docs=read(base.R/f'cohort-{s//100*100+1}'/'frozen.json')['docs']
    jobs={};slots={}
    for k in ['initial','set','native']:
        for j,t in enumerate(docs[k][str(s)]):
            slots.setdefault(t,j)
    for mid,text in q['texts'].items():
        h=digest(text)[:24]
        if h in jobs:continue
        candidates=[]
        for j in ([slots[text]] if text in slots else range(3)):
            for ns in [TEMP,'mini-set-v1']:
                tags=[f'{ns}/{s}/{j}/{r}/{h}' for r in (1,2,3)]
                if all((ROOT/'records'/(k+'.json')).exists() for k in tags):candidates.append(tags)
        jobs[h]=candidates[0] if candidates else [f'{NAME}-read/{s}/2/{r}/{h}' for r in (1,2,3)]
    return jobs
def freeze():
    disk();lock()
    teams={str(s):select(s,trials(s)) for s in SEEDS}
    alljobs={k:gettags(int(k),q) for k,q in teams.items()}
    def joblist(arms):
        todo={}
        for k,q in teams.items():
            for a in arms:
                for mid in q['arms'][a]:
                    h=digest(q['texts'][mid])[:24]
                    todo[k+'/'+h]=alljobs[k][h]
        return todo
    def need(arms):return 6*sum(t.startswith(NAME+'-read/') for tags in joblist(arms).values() for t in tags)
    arms=[]
    for label,keys in groups().items():
        if need(arms+keys)>324:break
        arms+=keys
    assert 'native' in arms and need(arms)<=324
    pan=panels()
    f=dict(prior=sha(OUT/'plan.json'),files={k:sha(OUT/k) for k in ('select_teams.py','evaluate.py','analyze.py')},
           teams=teams,panel=digest(pan),arms=arms,jobs=joblist(arms),calls=need(arms))
    lock_json(OUT/'frozen.json',f)
    return f
if __name__=='__main__':
    disk()
    if sys.argv[1]=='panels':
        p=panels()
        print(p['checked'],len(p['cases']))
    elif sys.argv[1]=='freeze':
        f=freeze();print(len(f['jobs']),len(f['arms']),f['calls'])
    elif sys.argv[1]=='dry':
        for s in SEEDS:
            old,m=base.start(s)
            q=select(s,{o:dict(v,id=o) for o,v in zip(OPS,m[6:11])})
            print(s,len(q['arms']),q['arms']['original'],q['arms']['rank_original'])
