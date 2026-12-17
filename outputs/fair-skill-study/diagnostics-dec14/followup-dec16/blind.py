"""Pre-write retrieval from training evidence alone. No test outcomes or generated test code."""
import math
from statistics import fmean
import numpy as np

def visible(case):
    if case['family']=='bp':
        # At policy choice the future stream is unavailable. No size or scale fields.
        return ()
    points=case['coordinates']
    n=len(points)
    distances=[[math.dist(x,y) for j,y in enumerate(points)if i!=j]for i,x in enumerate(points)]
    compact=math.sqrt(n)*fmean(min(row)for row in distances)/max(fmean(fmean(row)for row in distances),1e-12)
    features=[math.log(n),compact]
    if case['family']=='cvrp':
        features.append(sum(case['demands'])/((n-1)*case['capacity']))
    return tuple(features)

def weights(train,hold,score):
    # score [3 slots, 12 selection cases]. Return expected indicator under uniform tie-breaking.
    assert score.shape==(3,12) and len(train)==12 and len(hold)==40
    assert all(case['family']==train[0]['family'] for case in train+hold)
    def split(v):
        z=(v>=v.max(axis=0,keepdims=True)-1e-9)
        return z/z.sum(0)
    mu=score.mean(1)
    fixed=np.repeat(mu[:,None],40,axis=1)
    if train[0]['family']=='bp':
        return dict(family=split(fixed),near=split(fixed))
    a=np.asarray([visible(c) for c in train])
    b=np.asarray([visible(c) for c in hold])
    scale=a.std(0)
    scale[scale<1e-12]=1
    nearest=np.argsort((((b[:,None]-a[None])/scale)**2).sum(-1),axis=1,kind='stable')[:,:3]
    local=score[:,nearest].mean(-1)
    return dict(family=split(fixed),near=split(.5*fixed+.5*local))

def archive_scores(s,method,docs,t):
    if method=='start':return np.zeros((3,2,36))
    if method=='postopt':
        rows=t.postprocessed(s)
        assert [v['skill']for v in rows]==docs
        return np.asarray([[v['selection']]*2 for v in rows])
    if method in ('opt','informed'):
        r=[]
        for j in range(3):
            folder=t.c.optpath(s,36,j) if s in t.DEV else t.home(s)/method/str(j)
            final=t.read(folder/'history.json')[-1]
            assert final['skill']==docs[j]
            r.append([final['selection']]*2)
        return np.asarray(r)
    actual=t.plan(s)[-1]if method in ('same','match','top') else method
    data=t.state(s,actual)
    members=data['members'][:18]
    by_id={v['id']:v for v in members}
    kept=[by_id[z] for z in data['rounds'][5]['ids']]
    if method=='same':kept=[max(kept,key=lambda v:v['individual'])]*3
    if method in ('match','top'):kept=t.selection.pooled(members)[method]
    assert [r['skill']for r in kept]==docs
    return np.asarray([r['observations']for r in kept])[:,:,84:]

def learn(t,s,frozen):
    # Reads only training exports, the 12 selection cases per family, and permitted inputs.
    policy={}
    hold=t.panel(s)
    for method,docs in frozen['docs'].items():
        svals=archive_scores(s,method,docs,t)
        assert svals.shape==(3,2,36)
        decision={}
        for setting,draw in [('one',svals[:,0]),('all',svals.mean(1))]:
            view={}
            for j,f in enumerate(t.c.inner.F):
                cases=t.env.CASES['selection'][j::3]
                rows=hold[40*j:40*j+40]
                view[f]=weights(cases,rows,draw[:,j::3])
            for option in ('family','near'):
                w=np.concatenate([v[option]for v in view.values()],axis=1)
                assert w.shape==(3,120) and np.allclose(w.sum(0),1)
                decision[setting+'_'+option]=w.tolist()
        policy[method]=decision
    return dict(rule='train-only-v1',seed=s,frozen=t.env.digest(frozen),weights=policy)

def evaluate(policy,x):
    # x is [slot, repeat, 120 cases]. The preselected slot does not depend on the repeat.
    ans={}
    for option,w in policy.items():
        val=(x*np.array(w)[:,None,:]).sum(axis=0)
        ans[option]=float(val.mean())
        for j,f in enumerate(('tsp','cvrp','bp')):
            ans[option+'_'+f]=float(val[:,40*j:40*j+40].mean())
    return ans

