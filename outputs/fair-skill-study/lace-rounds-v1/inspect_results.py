"""Post-hoc diagnostics of retained members and paired seeds with execution failures."""
import json,csv
from analyze_rounds import DIR,names,families,read,avg,digest,sha
def main():
    rows=read('results.json')['by_seed']
    p=read('frozen.json')['teams'];raw=read('scores.json')['rows']
    assert sha('training-inputs.json')==read('training-lock.json')['source']['instances.json']
    programs=read('test-programs.json')
    assert set(programs)==set(raw)
    for tag,entry in programs.items():
        assert {k:digest(v) for k,v in entry['sources'].items()}==raw[tag]['code']
    detail=[]
    for s in p:
        for a in names:
            mat=[[avg(v) for v in zip(*(raw[t]['scores'] for t in row))] for row in p[s]['tags'][a]]
            if a in names[2:]:
                ops={m['id']:m['operator'] for m in read(f'history/{s}/{a}/g5.json')['members']}
                ids=p[s]['ids'][a]
            else:
                ids=['slot-1','slot-2','slot-3'];ops=dict.fromkeys(ids,a)
            for i,row in enumerate(mat):
                change=[x-max(m[j] for k,m in enumerate(mat) if k!=i) for j,x in enumerate(row)]
                for k,f in enumerate(families):
                    part=slice(k*40,(k+1)*40);q=change[part]
                    detail.append([s,a,ids[i],ops[ids[i]],f,avg(row[part]),sum(x>1e-8 for x in q),
                                avg(max(x,0) for x in q),','.join(str(n+1) for n,x in enumerate(q) if x>1e-8)])
    with (DIR/'member-wins.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['seed','method','id','origin','family','mean','unique_wins','loss_if_removed','case_numbers']);w.writerows(detail)
    print(*[r for r in detail if r[0]=='802' and r[1]=='joint' and r[4]=='cvrp'],sep='\n')
    keep=[s for s,v in rows.items() if all(v[a]['invalid']==0 for a in ('joint','native'))]
    assert keep==['701','702','801','802']
    errors={t:dict(count=len(v['errors']),first=v['errors'][0]) for t,v in raw.items() if v['errors']}
    result=dict(errors=errors)
    for label,seeds in [('all',list(p)),('no_failure_either_side',keep)]:
        result[label]=dict(seeds=seeds,means={a:{k:avg(rows[s][a][k] for s in seeds) for k in ('U','within','redraw','fixed_3rd','absolute')} for a in ['joint','native']})
    h=read('history/802/LR/g5.json')['members']
    assert h[3]['skill']==read('history/802/joint/g5.json')['members'][3]['skill']
    assert p['802']['tags']['LR']==p['802']['tags']['joint']
    diff=[max(a,b,d)-max(a,b,c) for a,b,c,d in zip(*(m['selection'] for m in h[:4]))]
    result['selection_s04']=dict(gain=avg(diff),case=read('training-inputs.json')['selection'][13]['id'],one_case=diff[13],contribution=diff[13]/36,other_mean=avg(diff[:13]+diff[14:]))
    (DIR/'failure-check.json').write_text(json.dumps(result,indent=1))
if __name__=='__main__':main()
