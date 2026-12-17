"""Postprocessing only. Re-use explicit panel, score records and output a compact paired audit."""
from pathlib import Path
import sys,itertools,statistics as stat,hashlib,json
from assess import ROOT, FAMILIES, metrics, digest, read, write
sys.path.insert(0,str(ROOT/'reading'))
from replication_gap import transform,analyze
from statistics import fmean
def summarize(rows,panel):
    r=metrics(rows,panel)
    x=transform(rows)
    assert int((x==-100).sum())==r['invalid_case_draws']
    per={f:analyze(x[:,:,[i for i,c in enumerate(panel) if c['family']==f]]) for f in FAMILIES}
    assert abs(r['set']-fmean(t['oracle'] for t in per.values()))<1e-8
    return dict(set=r['set'],gain=r['gain'],within=fmean(t['oracle_gain'] for t in per.values()),
        redraw=fmean(t['gain_new'] for t in per.values()),invalid=r['invalid_case_draws'],worst=fmean(sorted(r['per_instance_set'])[:24]),
        **r['by_family'])
def report(by,arm,out):
    seeds=sorted(by[arm])
    assert len(seeds)==6 and all(sorted(x)==seeds for x in by.values())
    fields=by[arm][seeds[0]].keys()
    def interval(a,b,k):
        v=[by[a][s][k]-by[b][s][k] for s in seeds]
        avg=fmean(v);w=2.570581835636314*stat.stdev(v)/(6**.5)
        return dict(diff=avg,lo=avg-w,hi=avg+w,values=v,wins=sum(t>1e-9 for t in v),ties=sum(abs(t)<=1e-9 for t in v))
    means={m:{k:fmean(z[k] for z in obs.values()) for k in fields} for m,obs in by.items()}
    diff={m:{k:interval(arm,m,k) for k in fields} for m in by if m!=arm}
    write(out/'comparison.json',dict(means=means,by_seed=by,paired=diff))
    for m,row in means.items():print(m,' '.join(f'{k} {v:.3f}' for k,v in row.items()))
    for m,v in diff.items():print(arm,'minus',m,*[f"{k} {v[k]['diff']:+.3f} [{v[k]['lo']:+.3f},{v[k]['hi']:+.3f}] W {v[k]['wins']} T {v[k]['ties']}" for k in ('set','within','redraw')])
def fetch(out,by,panel):
    locked=read(out/'frozen.json')
    raw=read(out/'scores.json')
    assert raw['signature']==locked['signature'] and raw['panel_hash']==digest(panel)
    for m,data in raw['results'].items():
        for seed,rows in data.items():
            assert all(r['skill_sha']==digest(locked['docs'][m][seed][r['slot']]) for r in rows)
            assert seed not in by.setdefault(m,{})
            by[m][seed]=summarize(rows,panel)
def stable():
    by={}
    for b in ('cohort-301','cohort-401'):
        panel=read(ROOT/'neutral-study'/b/'instances.json')
        for name in ('neutral-study','free-study','stable-study'):
            p=ROOT/name/b
            assert read(p/('panel.json' if name=='free-study' else 'instances.json'))==panel
            fetch(p,by,panel)
    report(by,'stable',ROOT/'stable-study')
if __name__=='__main__':stable()
