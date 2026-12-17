"""Deterministic pre-test selection and pilot manifest. No paid calls."""
from train import *
import numpy as np
from itertools import combinations
from functools import lru_cache
from statistics import fmean
from resilience import choice as previous
from confirm_run import anchor
from replicate_hybrid import cases_in,fingerprint
from assess import make_panel
from collections import Counter
TEMP='fair-confirm-readout'
def history(pool):
    uniq={}
    for m in pool:uniq.setdefault(m['skill'],m)
    return list(uniq.values())
def family(t):
    return np.mean([np.asarray([x[k] for x in t]).max(0).reshape(-1,3).mean(0) for k in ('robust_d','robust_s')],axis=0)
def pack(seed,guarded):
    old,m=start(seed)
    last=old+m[-3:]
    pool=history(m)
    starts=[z['skill'] for z in m[:3]]
    assert starts==read(ROOT/'neutral-study/common.json')
    orig=list(prior.choose(last))
    assert orig==read(R/f'seed-{seed}/set/final.json')['docs']
    p0=previous(last);pa=previous(pool)
    ref=family(m[:3])
    bad={v['id']:int((prior.data([v])[:,:,:84]==-100).any()) for v in pool}
    def single(v):return -bad[v['id']],v['individual']
    champion=max(pool,key=single)
    def rank(t,penalize=False):
        a=family(t)
        pen=np.maximum(ref-a,0).mean() if penalize else 0.
        return -sum(bad[z['id']] for z in t),round(float(a.mean()-pen),10),round(fmean(v['individual'] for v in t),10)
    tri=list(combinations(pool,3))
    assert list(max(tri,key=rank))==list(pa['max_only'])
    teams=dict(final_cross=orig,all_cross=prior.choose(pool),final_max=p0['max_only'],all_max=pa['max_only'],
        backup=pa['hold_one_out'],keep_best=max((t for t in tri if champion in t),key=rank),
        family_guard=max(tri,key=lambda t:rank(t,True)),
        personal=sorted(sorted(pool,key=single,reverse=True)[:3],key=lambda m:m['id']))
    if guarded:teams['guard_cs']=prior.choose(old+m[-3:-1]+[read(OUT/f'proposal-{seed}.json')])
    k=str(seed);co='cohort-'+str(seed//100*100+1)
    base=read(R/co/'frozen.json')['docs']
    earlier=read(ROOT/'resilience-study'/'confirm'/co/'frozen.json')['docs']
    docs={'initial':starts, 'native':[read(R/f'seed-{k}/chain-{j}/final.json')['skill'] for j in range(3)]}
    assert starts==base['initial'][k] and docs['native']==base['native'][k]
    ids={}
    for key,team in teams.items():
        docs[key]=anchor([v['skill'] for v in team],starts)
        assert len(set(docs[key]))==3
        ids[key]=[next(m['id'] for m in team if m['skill']==text) for text in docs[key]]
    assert docs['final_cross']==base['set'][k]
    assert docs['all_max']==earlier['max_only'][k] and docs['backup']==earlier['hold_one_out'][k]
    return dict(text=docs,ids=ids,unique=len(pool),best=champion['id'])
def tags(arms):
    tags={}
    for s,t in arms.items():
        for name,team in t['text'].items():
            for j,text in enumerate(team):
                for r in (1,2,3):
                    suffix=f'{s}/{j}/{r}/{digest(text)[:24]}'
                    if suffix in tags:assert tags[suffix]==text
                    tags[suffix]=text
    return tags
def cache(tag):return ROOT/'records'/(tag+'.json')
def has_old(suffix):
    return cache(f'{TEMP}/{suffix}').exists()
def panels():
    hist=set()
    for folder,dirs,files in os.walk(ROOT.parent):
        dirs[:]=[n for n in dirs if n not in ('calls','scores','program-scores','records','logs','locks','__pycache__',NAME,'.git','node_modules')]
        for f in files:
            if f not in ('instances.json','panel.json','panels.json','cases.json','locked.json'):continue
            p=Path(folder)/f
            hist.update(fingerprint(c) for c in cases_in(read(p)) if 'items' in c or 'coordinates' in c)
    assert len(hist)>720
    seen=set();pans=[]
    for part in ['a','b']:
        panel=make_panel(env.benchmarks,panel_key='mini-set-2026-12-13/v1/new/'+part)
        cases=[dict(c,id=c['id'].replace('confirm-',f'mini-{part}-')) for i,c in enumerate(panel) if i%40<8]
        assert len(cases)==24 and set(Counter((c['family'],c['size'],c['group']) for c in cases).values())=={2}
        pans.append(cases)
        for c in cases:
            fp=fingerprint(c)
            assert fp not in hist|seen
            seen.add(fp)
    return pans,len(hist)
def freeze(dry=False):
    disk()
    if not dry:lock()
    teams={str(s):pack(s,not dry) for s in SEEDS}
    omitted=[]
    def need():return 78+6*sum(not has_old(t) for t in tags(teams))
    for arm in ['personal','family_guard','keep_best']:
        if need()>270:
            for item in teams.values():
                del item['ids'][arm],item['text'][arm]
            omitted.append(arm)
    for s,item in teams.items():
        print(s,'best',item['best'],{k:','.join(v) for k,v in item['ids'].items()})
    print('total calls',need(),'omitted',omitted,flush=True)
    assert need()<=270
    if dry:return
    p=OUT/'panels.json'
    if p.exists():pan=read(p)
    else:
        a,h=panels();pan={'cases':a,'historical_cases_checked':h}
        lock_json(p,pan)
    plan=dict(training=sha(OUT/'training-plan.json'),code={s:sha(OUT/s) for s in ['choose.py','readout.py','metrics.py']},
              panel_hash=digest(pan),teams=teams,omitted=omitted,planned_calls=need(),readouts={t:('cached' if has_old(t) else 'new') for t in tags(teams)})
    lock_json(OUT/'locked.json',plan)
    return plan
if __name__=='__main__':freeze('--dry' in sys.argv)
