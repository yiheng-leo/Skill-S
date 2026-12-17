"""Check all saved trajectories against the five predeclared decision rules."""
import json, math
from run import ROOT, IDS
from skill_s.evaluation import objective
maps=json.loads((ROOT/'instances.json').read_text())
for label in IDS:
    def rule(c,depot,choices,cap,dem,d):
        if label=='2B' and c==0: return min(choices,key=lambda j:(-d[0][j],j))
        if label=='1B':
            shortlist=sorted(choices,key=lambda j:(d[c][j],j))[:3]
            return min(shortlist,key=lambda j:(-dem[j],d[c][j],j))
        if label in ('1A','2B'):return min(choices,key=lambda j:(d[c][j],j))
        j=min(choices,key=lambda j:(d[c][j]+d[j][0]-d[c][0],j))
        return 0 if label=='3B' and c and d[c][j]>max(d[c][0],d[0][j]) else j
    traces=json.loads((ROOT/'frozen'/f'{label}-tours.json').read_text())
    for m,t in zip(maps,traces,strict=True):
        a=[]; objective(m,rule,record=a)
        assert a==t['actions'],(label,m['id'])
    print(label, 'verified on all 120')
