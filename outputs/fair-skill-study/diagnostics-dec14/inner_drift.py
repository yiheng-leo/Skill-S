"""Post-hoc one-term diagnostic for a specific failure. Never used in training."""
import json,statistics as st
from pathlib import Path
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text())
def paired(a,b):
    d=[x-y for x,y in zip(b,a,strict=True)]
    return dict(n=len(a),mean_a=st.mean(a),mean_b=st.mean(b),win=sum(t>1e-8 for t in d),tie=sum(abs(t)<=1e-8 for t in d),loss=sum(t< -1.e-8 for t in d),median_change=st.median(d))
def compare():
    paths=sorted((D/'pilot').glob('*/*/*.json'))
    assert len(paths)==90
    zz={str(p.relative_to(D)):read(p)for p in paths}
    report={}
    for part in ['all','tsp','cvrp','bp','minimal','simple','A-strict','B-strict','A-flex','B-flex']:
        series=[z for p,z in zz.items()if part=='all'or '/'+part+'/'in p or p.endswith('/'+part+'.json')]
        active=[z for z in series if not any(-100 in t['design'] for t in z)]
        d=[[st.mean(t['design']) for t in z]for z in active]
        a=paired([st.mean(t[:5])for t in d],[st.mean(t[-5:])for t in d])
        b=paired([t[1]for t in d],[t[-1]for t in d])
        report[part]=dict(complete_window=a,complete_endpoints=b,n_total=len(series))
        print(part,len(series),a['n'],round(a['mean_a'],2),round(a['mean_b'],2),a['win'],a['tie'],a['loss'])
    return report
def replay():
    from inner import env,health,F,save
    z=read(D/'pilot/91403/A-strict/tsp.json')
    h=z[-1]['source']
    term='(min(distances[k][m] for m in pending if m != k) if len(pending) > 1 else 0)'
    assert h.count(term)==1
    changed=h.replace(term,'0')
    assert z[15]['design']==z[1]['design'] and z[16]['design']==z[-1]['design']
    rows={}
    for split in ('design','selection'):
        idx=F.index('tsp')
        cases=env.CASES[split][idx::3]
        v={}
        for key,src in [('h16',z[15]['source']),('h17',z[16]['source']),('h20',h),('h20_without_term',changed)]:
            health()
            x=env.execute(src,cases)
            v[key]=[100*(c/r['cost']-1) for c,r in zip(env.REFS[split][idx::3],x,strict=True)]
        assert v['h16']==v['h20_without_term']
        if split=='design':assert v['h16']==z[15]['design'] and v['h17']==z[16]['design'] and v['h20']==z[19]['design']
        rows[split]=dict(scores=v,h16_to_h17=paired(v['h16'],v['h17']),h20_to_reverted=paired(v['h20'],v['h20_without_term']))
        print(split,rows[split]['h20_to_reverted'])
    save(D/'inner-drift.json',dict(note='Exploratory after inspecting all runs. No skill change, no model calls, no model selection. H20 with the second-step term set to zero, all other code unchanged. Measured with the original worker.',example='91403/A-strict/tsp',term=term,rows=rows,comparisons=compare()))
if __name__=='__main__':replay()
