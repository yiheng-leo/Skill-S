"""Matched A/B wording comparisons, no model calls. Never modifies logs."""
import itertools,collections,statistics,json
from statistics import fmean as avg
from pilot_scores import D,get,tree,s,isgood,key,delta,stats,replay
def main():
    plan=get(D/'inner-design.json')
    group=plan['blocks'];fam=plan['families']
    arms=('strict','drop','flex')
    data={}
    for b,x,f in itertools.product(group,'AB',fam):
        for a in arms:
            path=D/f'pilot/{b}/{x}-{a}/{f}.json' if a!='drop' else D/f'words/drop/{b}/{x}/{f}.json'
            z=get(path) if path.exists() else []
            for i,t in enumerate(z):
                assert t['kept']==1+max(range(i+1),key=lambda j:key(z[j]))
                assert len(t['design'])==28 and len(t['selection'])==12
            data[b,x,f,a]=z
    end=min(map(len,data.values()))
    out={'depth':end,'first_fixed':{},'matched':{},'changes':{},'budget':{}}
    print('depth',end,'N',len(data))
    if (D/'words/same-first.json').exists():
        branch=get(D/'words/same-first.json')
        for a in arms:
            q=branch[a]
            rows=q['pairs']
            assert len(rows)==30
            for b,x,f in itertools.product(group,'AB',fam):
                el=get(D/f'words/same-first/{b}/{x}-{a}/{f}.json')
                assert el['choose2']==(key(el)>key(data[b,x,f,'strict'][0]))
            out['first_fixed'][a]=dict(q['counts'],direct=q['direct_mean'],retained=q['retained_mean'],
                seed_gains=[avg(row['retained_change']for row in rows if row['seed']==b)for b in group])
            print(a,out['first_fixed'][a])
    if end>=2:
        for a in arms:
            for xx,ff,t in [('AB',fam,'all'),('A',fam,'A'),('B',fam,'B')]+[('AB',[f],f) for f in fam]:
                bundles=[[data[b,x,f,a] for x in xx for f in ff]for b in group]
                allz=sum(bundles,[])
                by_n={}
                for n in range(1,end+1):
                    by_n[n]=dict(retained=stats([avg(s(z,n)for z in zs)for zs in bundles]),
                        cur_design=avg(avg(z[n-1]['design'])for z in allz),
                        design=avg(avg(z[z[n-1]['kept']-1]['design'])for z in allz),
                        failed=sum(not isgood(z,n) for z in allz),
                        raw_failed=sum(-100 in z[n-1]['design'] for z in allz))
                d=[s(z,end)-s(z,2) for z in allz]
                out['matched'][a+'-'+t]=dict(curves=by_n,net=delta(d),paired=delta([avg(s(z,end)-s(z,2)for z in zs)for zs in bundles]),
                    new_after_2=sum(z[end-1]['kept']>2 for z in allz),
                    any_behavior=sum(any(t['design']!=z[1]['design']for t in z[2:end])for z in allz),
                    raw_errors_after2=sum(-100 in t['design']for z in allz for t in z[2:end]))
                if t=='all':
                    print(a,[(n,round(v['retained']['mean'],3))for n,v in by_n.items()if n in (1,2,5,10,20)],'wins',delta(d)['win'],'losses',delta(d)['loss'])
        for a in ('drop','flex'):
            d0=out['matched']['strict-all']['paired']['values']
            d1=out['matched'][a+'-all']['paired']['values']
            out['changes'][a]=delta([u-v for u,v in zip(d1,d0)])
        for c,r,n in [(10,5,2),(10,2,5),(10,1,10),(20,4,5),(20,2,10),(20,1,20)]:
            if end<n:continue
            out['budget'][f'{r}x{n}']={a:avg(replay([data[b,x,f,a]for b in group],r,n)for x,f in itertools.product('AB',fam))for a in arms}
    (D/'wording_summary.json').write_text(json.dumps(out,indent=1,allow_nan=False))
if __name__=='__main__':main()

