"""Post-hoc explanation only, reconstruct contributions on the frozen panel. Standard library."""
from analyze import load,OUT,OPS,digest
from statistics import fmean as avg
import json
def main():
    p=load('frozen.json');scores=load('scores.json')['rows'];r=load('results.json')
    details={}
    for s,q in p['teams'].items():
        ids=q['arms']
        def rows(mid):
            return [scores[z]['scores'] for z in p['jobs'][s+'/'+digest(q['texts'][mid])[:24]]]
        def val(mid):
            return list(map(avg,zip(*rows(mid))))
        def perf(k):
            return list(map(max,zip(*(val(mid) for mid in ids[k]))))
        line=details[s]={}
        for o in OPS:
            k='swap_'+o
            if k not in p['arms']:continue
            before=perf('skip');now=perf(k)
            diff=[a-b for a,b in zip(now,before)]
            assert abs(avg(now)-r['fresh_both']['by_seed'][s][k]['U'])<1e-8
            rec=line[o]=dict(joined=o in ids[k],prior=ids['skip'],after=ids[k],delta=avg(diff),vs_original=avg(now)-avg(perf('original')))
            if rec['joined']:
                rec['members']={i:avg(val(i)) for i in set(ids[k]+ids['skip'])}
                rec['cases']={}
                for g,f in enumerate(['TSP','CVRP','BP']):
                    indices=range(16*g,16*(g+1))
                    v=[diff[j] for j in indices]
                    others=[i for i in ids[k] if i!=o]
                    consistent=sum(min(x[j] for x in rows(o))>max(x[j] for i in others for x in rows(i))+1.e-9 for j in indices)
                    rec['cases'][f]=dict(won=sum(x>1e-9 for x in v),lost=sum(x< -1e-9 for x in v),
                        delta=avg(v),strictly_above_both_other_members_all_draws=consistent)
                print(s,o,round(rec['delta'],4),[(f,u['won'],u['lost'],round(u['delta'],3),u['strictly_above_both_other_members_all_draws']) for f,u in rec['cases'].items()])
    (OUT/'breakdown.json').write_text(json.dumps(details,indent=1))
if __name__=='__main__':main()
