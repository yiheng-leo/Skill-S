"""Diagnose fragile programs on historic trials via training-observable controls only.

Compares both arms with the same hypothetical rule. This is not the headline
protocol. It does not generate new code or add the reference as an option.
"""
from pathlib import Path
import json,sys,itertools
from statistics import fmean
import replication_gap as gap
np=gap.np
ROOT=gap.ROOT
read=gap.read
def evaluate(bank, sel):
    out={}
    for rule in ['raw','invalid','valid_best']:
        x=bank.copy()
        # replace an invalid implementation by a *sibling implementation of the exact same text*,
        # pre-selected on the 28 design examples; no use of test performance or reference outputs.
        for i in range(3):
            best=max(range(3),key=lambda r:(-sum(sel[i,r]<=-100),fmean(sel[i,r])))
            for r in range(3):
                if (rule=='invalid' and (sel[i,r]<=-100).any() and (sel[i,best]>-100).all()) or rule=='valid_best':
                    x[i,r]=bank[i,best]
        a=x.mean(1)
        out[rule]=dict(mean=a.max(0).mean(),fixed=a.mean(1).max(),invalid=int((x<=-100).sum()),
                     killed=int(np.all((x<=-100),axis=(1,2)).sum()),case_oracle=a.max(0).mean()-a.mean(1).max(),
                     typical=x.mean())
    return out
def analyze(path, arms):
    folder=ROOT/path;raw=read(folder/'scores.json')['results']
    orig=ROOT/'replication'/'confirmation' if folder.parent.name=='format-control' else folder
    panel=read(orig/('instances.json' if (orig/'instances.json').exists() else 'panel.json'))
    for label,k in arms.items():
        for seed,rows in raw[k].items():
            x=gap.transform(rows)
            all_des=np.zeros((3,3,84))
            for row in rows:
                r=read(ROOT/'records'/(row['tag']+'.json'))
                assert r['sources']==row['sources']
                all_des[row['slot'],row['rep']-1]=r['design']
            for i,f in enumerate(gap.FAMILIES):
                y=x[:,:,[j for j,c in enumerate(panel) if c['family']==f]]
                d=all_des[:,:,i::3]
                assert y.shape==(3,3,40)
                for policy,z in evaluate(y,d).items():
                    yield dict(method=label,seed=seed,family=f,rule=policy,design_failed=int((d<=-100).any(2).sum()),
                               test_failed=int((y<=-100).any(2).sum()),**z)
def main():
    plan={'past':[('confirmation',{'Skill-S':'Skill-S','SkillOpt':'SkillOpt'}),('format-control/confirmation',{'Skill-S':'original','SkillOpt':'native'})]}
    if '--new' in sys.argv:
        plan['new']=[(f'neutral-study/cohort-{b}',{k:k for k in ('initial','native','skills','individual')}) for b in [301,401]]+[(f'free-study/cohort-{b}',{'free':'free'})for b in [301,401]]
    out={}
    for title,p in plan.items():
        rows=[q for stage,arms in p for q in analyze(stage,arms)]
        out[title]=rows
        for m in sorted(set(t['method'] for t in rows)):
            for r in ['raw','invalid','valid_best']:
                data=[t for t in rows if t['method']==m and t['rule']==r]
                assert len(data)==18
                print(title,m,r,*[round(fmean(t[k] for t in data),3) for k in ['mean','fixed','case_oracle','typical']],
                      *[sum(t[k] for t in data) for k in ['invalid','design_failed','test_failed']])
    (gap.HERE/'program-replay.json').write_text(json.dumps(out,indent=1))
if __name__=='__main__':main()
