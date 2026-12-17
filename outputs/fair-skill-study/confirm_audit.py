"""Replay every text edit, survival step and member record using local logs only."""
from collections import Counter
from unittest.mock import patch
import json
import confirm_skill as s
import mechanism as mech
import forward_skill as prior
from confirm_native import SEEDS,OUT,check_inputs,COMMON
from assess import read,digest,write
from statistics import fmean
def review():
    results={};actual=Counter()
    for seed in SEEDS:
        folder=OUT/f'seed-{seed}/set'
        data=read(folder/'state.json')
        assert len(data['members'])==18 and len(data['history'])==36
        assert [m['skill'] for m in data['members'][:3]]==check_inputs()
        team=[];stats=Counter();batches=[];alltexts=set()
        for g in range(6):
            batch=[]
            for j in range(3):
                idx=g*3+j;m=data['members'][idx]
                mid='s%02d'%(idx+1)
                tag=f'{s.ARM}/{seed}/{mid}'
                if g:
                    def cache(t,prompt,system,**kwargs):
                        r=read(prior.ROOT/'calls'/(t+'.json'))
                        req=r['request']
                        assert req['messages']==[dict(role='system',content=system),dict(role='user',content=prompt)]
                        assert all(req[k]==v for k,v in kwargs.items())
                        return s.env.strip_fence(r['completion']['choices'][0]['message'].get('content') or '')
                    with patch.object(s.env,'llm',cache):
                        op,parents,skill=mech.author(s.env,tag,g,j,team)
                    assert (op,parents,skill)==(m['operator'],m['parents'],m['skill'])
                    _,i,k,_,_=prior.target(team,g,j)
                    if op=="CS":
                        k=(sum(1+t%2 for t in range(1,g))+(j==2)+seed)%3
                        i=next(idx for idx,p in enumerate(team) if f"Designated parent {p['id']} to modify:" in read(prior.ROOT/"calls"/(tag+"/propose.json"))["request"]["messages"][-1]["content"])
                    stats[op+'_'+prior.FAMILIES[k]]+=1
                    stats['unchanged']+=int(skill==team[i]['skill'])
                tags=[tag+'/a' if g else f'{COMMON}/{seed}/initial/{j}',tag+'/b']
                assert tags==m['tags']
                rs=[read(prior.ROOT/'records'/(t+'.json')) for t in tags]
                assert all(r['signature']==s.env.digest([t,m['skill'],'sequential']) for r,t in zip(rs,tags))
                assert s.alg.member(s.env,rs,tags,mid,m['skill'],m['operator'],m['parents'])==m
                batch.append(m);alltexts.add(m['skill'])
            team=list(s.choose(team+batch))
            row=data['rounds'][g]
            assert [m['id'] for m in team]==row['retained']
            sel=fmean(max(v) for v in zip(*(m['selection'] for m in team)))
            assert abs(row['selection_mean']-sel)<1e-8 and abs(row['merit']-s.merit(team))<1e-8
            batches.append(dict(slot=6*(g+1),selection=sel,merit=row['merit'],retained=row['retained']))
        assert read(folder/'final.json')['docs']==team
        stats['distinct']=len(alltexts)
        stats.update('retained_'+m['operator'] for m in team)
        actual.update(stats)
        results[str(seed)]=dict(stats=stats,rounds=batches)
        print(seed,stats['distinct'],stats['unchanged'],row['retained'],[round(x['selection'],3) for x in batches])
    print(actual)
    write(OUT/'edit-audit.json',dict(seeds=results,total=actual))
if __name__=='__main__':review()
