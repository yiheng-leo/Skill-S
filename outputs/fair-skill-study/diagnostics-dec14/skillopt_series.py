"""Reproduce proposal-level and retained SkillOpt values on shared selection instances."""
import json,csv
from pathlib import Path
from statistics import fmean
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text())
def trace(name,p,old):
    h=read(p/'history.json')
    assert len(h)==12
    a=[fmean(h[0]['selection'])]
    b=a.copy()
    rows=[(a[0],b[0],'start',False,-100 in h[0]['selection'])]
    for v in h[1:]:
        tag=v['proposed_tag']
        if old:
            tag=tag.replace('fair-skillopt/','fair-confirm-native/').replace('fair-common/','fair-confirm-common/')
        item=read((D.parent/'records' if old else D)/(tag+'.json'))
        x=item['selection']
        assert len(x)==len(v['selection'])==36
        a.append(fmean(x)); b.append(fmean(v['selection']))
        assert abs(max(a)-b[-1])<1e-8
        assert (b[-1]>b[-2]+1e-9)==v["action"].startswith('accept')
        rows.append((a[-1],b[-1],v['action'],v.get('reused',False),-100 in x))
    return dict(label=name,proposed=a,kept=b,rows=rows)
def collect():
    simple=[trace(f'{s} · {i+1}',D/f'outer/runs/{s}/simple/opt/b36-k3/{i}',False)for s in (91501,91502,91503)for i in range(3)]
    detail=[trace(f'{s} · {"ABC"[i]}',D.parent/f'confirm-study/seed-{s}/chain-{i}',True) for s in (701,702,703,801,802,803)for i in range(3)]
    for a,b in zip(detail,read(D/'gate_audit.json')['SkillOpt']['rows']):assert max(abs(q-w)for q,w in zip(a['kept'],b['gate']))<1.e-8
    return simple,detail
def average(v,field):return [fmean(x)for x in zip(*(t[field]for t in v))]
if __name__=='__main__':
    with (D/'skillopt-steps.csv').open('w',newline='')as csv_file:
        out=csv.writer(csv_file)
        out.writerow(['starter','seed','chain','evaluation','proposed','kept','action','reuse','any_invalid'])
        for group,t in zip(('simple','detailed'),collect()):
            for r in t:
                for i,q in enumerate(r['rows']):out.writerow([group,*r['label'].split(' · '),i+1,*q])
            for k in ('proposed','kept'):
                val=sum((s[k] for s in t),[])
                print(group,k,'range',round(min(val),2),round(max(val),2),'mean',*[round(x,3) for x in average(t,k)])
            print('all',len(t),'unchanged',sum(q['kept'][0]==q['kept'][-1]for q in t))
            print('invalid',*[sum(ti['rows'][k][4]for ti in t)for k in range(12)])

