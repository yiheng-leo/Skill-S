"""Development sensitivity only. Original -100 remains the headline score."""
import json,statistics,collections,itertools
from pathlib import Path
from outer_summary import metrics,read,SEEDS,GROUPS,D,Q,guard
def scores(z,r):
    grid=[]
    for i in range(3):
        parts=[]
        for v in z[3*i:3*i+3]:
            y=[]
            for start in (0,40,80):
                x=v['scores'][start:start+40]
                if r=='program' and -100 in x:y.extend([0.]*40)
                elif r=='case':y.extend([0. if q==-100 else q for q in x])
                else:y.extend(x)
            parts.append(y)
        grid.append(parts)
    a=metrics(grid)
    return {k:a[k]for k in ('set','single_draw','fixed','gain','held_set','held_gain','failures','failed_programs')}
def main():
    guard()
    labels=[*GROUPS,'format-36-3-evo']
    d={}
    for label in labels:
        v={}
        for s in SEEDS:
            p=Q/'scores'/f'{s}-{label}.json'
            if not p.exists():continue
            z=read(p)['rows'];assert len(z)==9
            x={k:scores(z,k)for k in ('raw','case','program')}
            errs=collections.Counter(e['error'].split(':')[0][:48] for r in z for e in r['errors'])
            assert sum(errs.values())==x['raw']['failures']
            v[s]=dict(x,errors=errs)
        if len(v)!=3:continue
        mean={k:{j:statistics.fmean(t[k][j]for t in v.values()) for j in v[s][k]} for k in ('raw','case','program')}
        d[label]=dict(mean=mean,details=v)
        print(label,*[round(mean[k]['set'],3) for k in mean],sum(x['raw']['failed_programs']for x in v.values()),'of',81)
    p=D/'failure_sensitivity.json'
    p.write_text(json.dumps(dict(interpretation='Diagnostic after observing primary scores. Keep every training decision unchanged. Raw = -100 for each failed case. Case = use reference for a failed case, score zero. Program = replace an entire implementation on that problem with reference when it failed anywhere on that panel. The latter uses observed failures and is a sensitivity check, not blind selection. Neither replay changes the original headline results.',rows=d),indent=1))
if __name__=='__main__':main()

