"""Quantify ties/invalidity and find one actual held-out illustration per comparison."""
from pathlib import Path
import json,statistics as st,collections
root=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text())
def make():
    cases=read(root/'instances.json')['audit']
    out={}
    for view in ('fresh','frozen'):
        metrics=[]
        for s in (42,43,44):
            a,b=[read(root/'readout'/f'{m}-{s}.json')[view] for m in ['Skill-S','SkillOpt']]
            freq=collections.Counter();cover=[];invalid=[]
            for i,(x,y) in enumerate(zip(a['per_case'],b['per_case'])):
                freq['w' if x>y+1e-8 else 'l' if y>x+1e-8 else 't']+=1
            for m in [a,b]:
                best=max(m['members'],key=st.mean)
                cover.append(sum(v>t+1e-8 for v,t in zip(m['per_case'],best)))
                invalid.append({'all':sum(v<=-100 for v in m['per_case']),'individual':sum(x<=-100 for member in m['members'] for x in member)})
            metrics.append(dict(seed=s,freq=freq,cases_improved_by_set=cover,invalid=invalid))
        out[view]=metrics
    (root/'case-comparison.json').write_text(json.dumps(out,indent=2))
    return out
if __name__=='__main__':print(make())
