"""Only recorded inputs and scores. No prompts, text or model samples are exported."""
import core as c, ledger, tables_abc as tab, readout
from statistics import fmean,median
import re,sys
import numpy as np
TASK_WORDS=re.compile(r'\b(?:tsp|cvrp|bp|bin packing|travel(?:l)?ing salesman|vehicle routing)\b',re.I)
ABBR=re.compile(r'\b(?:tsp|cvrp|bp)\b',re.I)
def outcomes(vector):
    return tuple(round(float(x),8)for x in vector)
def describe(tags,rec):
    docs=[a['skill']for a in rec]
    return dict(n_draws=len(tags),unique_texts=len(set(docs)),starter_slots=docs.count(c.S0),
       mean_chars=fmean(map(len,docs)),median_chars=median(map(len,docs)),max_chars=max(map(len,docs)),
       over_4400=sum(len(d)>4400 for d in docs),named_slots=sum(bool(TASK_WORDS.search(d))for d in docs),
       abbreviations=sum(bool(ABBR.search(d))for d in docs),
       distinct_scores=len({outcomes(x['selection'])for x in rec}),
       distinct_sources=len({tuple(x['sources'][f]for f in c.inner.F)for x in rec}),
       design_valid_draws=sum(-100 not in x['design']for x in rec),
       selection_valid_draws=sum(-100 not in x['selection']for x in rec))
def feature(s,b,k,book):
    steps=book.stream(s,k,b)
    alltags=sorted({t for r in steps for t in r['attempts']})
    assert len(alltags)==steps[-1]['draws']
    tags=[g[0]for g in steps[-1]['retained']]
    rows=[tab.load(s,tag)for tag in tags]
    slot=describe(tags,rows)
    out=dict(seed=s,budget=b,method=k,train_tokens=steps[-1]['train_tokens'],train_draws=len(alltags),
        **tab.pre(describe(alltags,[tab.load(s,t) for t in alltags]),'evaluated_'),
        **tab.pre(slot,'export_'))
    assert out['evaluated_unique_texts']==steps[-1]['n_texts']
    return out,alltags
def draft_stats(s,b,k,stage,tags):
    data=[tab.load(s,t)for t in tags]
    assert len(tags)==len(set(tags))
    for j,f in enumerate(c.inner.F):
        a=data
        chosen=[rec['selected'][f]for rec in a]
        hs=[[q['design'] for q in rec['trials'][f]]for rec in a]
        x=np.array(hs)
        assert x.shape==(len(a),2,28)
        def source(rec,i):
            return rec['trials'][f][i]['source']
        equal=sum(source(r,0)==source(r,1)for r in a)
        selected=x[np.arange(len(a)),np.array(chosen)-1,:]
        valid=(x!=-100).all(-1)
        keep=valid.all(1)
        d=x[:,1].mean(1)-x[:,0].mean(1)
        z=np.array([r['selection'][j::3]for r in a])
        assert np.array_equal(selected,np.array([r['design'][j::3]for r in a]))
        assert z.shape==(len(a),12)
        assert chosen.count(2)==sum(c.inner.key(rec['trials'][f][1])>c.inner.key(rec['trials'][f][0])for rec in a)
        yield dict(seed=s,budget=b,method=k,stage=stage,problem=f,
            evaluated=len(tags),h1_clean=valid[:,0].sum(),h2_clean=valid[:,1].sum(),both_clean=keep.sum(),
            chose_h2=chosen.count(2),same_code=equal,same_vector=np.isclose(x[:,0],x[:,1],atol=1e-9,rtol=0).all(-1).sum(),
            different_h2_loses=(d[keep]< -1e-9).sum(),same_score_on_clean=(np.abs(d[keep])<=1e-9).sum(),different_h2_wins=(d[keep]>1e-9).sum(),
            both_clean_mean_h2_minus_h1=float(d[keep].mean()) if keep.any()else '',
            h1_score=x[:,0].mean(),h2_score=x[:,1].mean(),kept_score=selected.mean(),kept_any_error=(selected==-100).any(1).sum(),
            selection_score=z.mean(),selection_any_error=(z==-100).any(1).sum(),selection_distinct=len({outcomes(g) for g in z}))
def run():
    book=ledger.Book()
    rows=[];trials=[]
    for s,k,bb in tab.frozen.jobs():
        budgets=[bb] if k=='opt' else [b for b in c.BUDGETS if b<=bb]
        for b in budgets:
            obs,tags=feature(s,b,k,book)
            rows.append(obs)
            trials.extend(draft_stats(s,b,k,'train',tags))
    for b,seeds in tab.ready().items():
        for s in seeds:
            plan,refs,bank=readout.retrieve(s,b)
            for k in tab.METHODS:
                tags=[t for slot in refs[k]for t in slot]
                trials.extend(draft_stats(s,b,k,'readout',tags))
    tab.save('text_and_code',rows)
    tab.save('drafts',trials)
    for k in ledger.OPTS:
        for b in c.BUDGETS:
            a=[r for r in rows if r['method']==k and r['budget']==b]
            if not a:continue
            print(k,b,len(a),'seeds',*(sum(r[v]for r in a)for v in ('train_draws','evaluated_unique_texts','evaluated_design_valid_draws',
                'export_abbreviations','export_over_4400')),round(fmean(r['export_mean_chars']for r in a)))
    if '--final'in sys.argv:
        assert len(rows)==72 and len(trials)==(72+180)*3
if __name__=='__main__':run()

