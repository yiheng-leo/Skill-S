"""Rebuild every donor choice without modifying the search, contacting a model or scoring test cases."""
import hashlib,sys
import trial as t,scoring,proposal as prop,proposal_replay as replay
from trial import st,env
from unittest.mock import patch
import numpy as np
import re
def main(stage):
    assert stage in ('dev','confirm')
    seeds=t.DEV if stage=='dev' else t.CONF
    records=[]
    original=prop.evidence
    def track(h,seed,i,old,members,prompt):
        txt=original(h,seed,i,old,members,prompt)
        assert h.variant=='transfer'
        f=txt.split(' design evidence.')[0]
        fi=st.F.index(f)
        def scores(x):
            grid=x['observations']
            return np.array([v[fi:84:3]for v in grid])
        available=members[:max(1,(i//3)*3)]
        live=old if old else [members[0]]
        current=np.array([np.minimum(*scores(v))for v in live]).max(0)
        ids=sorted(range(28),key=lambda j:(current[j],j))[:8]
        def quality(u):
            val=scores(u)
            return bool((val>-100).all()),np.minimum(*val)[ids].mean(),val.mean()
        donor=max(available,key=quality)
        avg=scores(donor)[:,ids].mean(1)
        j=int(avg[1]<avg[0])
        source=donor['examples'][f][j]
        snippet=source[:1500]if source[:1500].strip()else '(No valid source recovered.)'
        assert snippet in txt
        assert f'{avg[0]:+.2f} and {avg[1]:+.2f}'in txt
        assert f'{current[ids].mean():+.2f}'in txt
        records.append(dict(seed=seed,id=f's{i+1:02d}',generation=i//3,family=f,donor=donor['id'],
              outside_live=int(donor['id']not in [v['id']for v in live]),
              different_text=int(donor['skill'] not in [v['skill']for v in live]),
              targeted_design_ids=' '.join(str(q+1)for q in ids),
              draw=j+1,mean_draw1=avg[0],mean_draw2=avg[1],live_floor=current[ids].mean(),
              donor_floor=np.minimum(*scores(donor))[ids].mean(),valid_on_design=int(quality(donor)[0]),
              contains_code=int(bool(source[:1500].strip())),cut=int(len(source)>1500),characters=min(1500,len(source)),
              digest=hashlib.sha256(snippet.encode()).hexdigest()))
        return txt
    with patch.object(env.evaluation,'TASKS',t.interface(stage=='confirm')),patch.object(prop,'evidence',track):
        for s in seeds:
            starts=len(records)
            out=replay.replay(s,'transfer')
            assert len(out)==len(records)-starts==17
            for r,w in zip(records[starts:],out):
                assert (r['id'],r['generation'])==(w['id'],w['generation'])
                for k in ('operator','accepted','retained','prior_document','same_as_parent','limit'):
                    r[k]=w[k]
    block=[]
    for f in ('all', *st.F):
        rows=[r for r in records if f=='all'or r['family']==f]
        y={k:sum(r[k]for r in rows) for k in ('outside_live','different_text','contains_code','valid_on_design','cut','accepted','retained','same_as_parent')}
        block.append(dict(family=f,proposals=len(rows),**y,
               outside_with_code=sum(r['outside_live']*r['contains_code']for r in rows),
               outside_retained=sum(r['outside_live']*r['retained']for r in rows),
               outside_new_retained=sum(r['different_text']*r['retained']*(1-r['prior_document'])for r in rows)))
    print(stage,block[0])
    scoring.out(stage+'_donors',records)
    scoring.out(stage+'_donor_summary',block)
if __name__=='__main__':main(sys.argv[1])
