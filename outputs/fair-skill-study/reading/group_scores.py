"""Matched 12-stratum decomposition. Each case belongs to exactly one of 12 strata."""
import sys,json,csv,math
from pathlib import Path
from statistics import fmean
from collections import Counter,defaultdict
from replication_gap import transform,analyze,read,ROOT
HERE=ROOT/'reading'
def make(name):
    loc=ROOT/name
    groups=defaultdict(lambda:defaultdict(dict));roles=['set','native','initial']
    fname={'tsp':'TSP','cvrp':'CVRP','bp':'bin packing'}
    label={'uniform':'均匀','clustered':'聚类','normal-capacity':'容量 40','tight-capacity':'容量 18','small-items':'尺度 32','larger-items':'尺度 58'}
    ids=set()
    for z in sorted(loc.glob('cohort-*')):
        panel=read(z/'instances.json');data=read(z/'scores.json')['results']
        assert len(data['set'])==3
        gs=defaultdict(list)
        for i,c in enumerate(panel):
            size=len(c['items']) if c['family']=='bp' else len(c['coordinates'])-int(c['family']=='cvrp')
            gs[(c['family'],size,c['group'])].append(i)
            ids.add((z.name,c['id']))
        assert len(gs)==12
        for k,ix in gs.items():
            assert len(ix)==10
            for m in roles:
                for s,rows in data[m].items():
                    x=transform(rows)[:,:,ix]
                    v=x.mean(axis=1).max(axis=0)
                    groups[k][m][s]=v.tolist()
    assert len(ids)==240
    rows=[]
    for k,data in groups.items():
        vals={m:[fmean(rec[s]) for s in sorted(rec)] for m,rec in data.items()}
        assert all(len(r)==6 for r in vals.values())
        dif=[a-b for a,b in zip(vals['set'],vals['native'])]
        difcases=[]
        for j in (0,3):
            seeds=sorted(data['set'])[j:j+3]
            difcases.extend(fmean(data['set'][s][i]-data['native'][s][i] for s in seeds) for i in range(10))
        r=dict(family=fname[k[0]],size=k[1],condition=label[k[2]],initial=fmean(vals['initial']),skill_s=fmean(vals['set']),skillopt=fmean(vals['native']),difference=fmean(dif),block1=fmean(dif[:3]),block2=fmean(dif[3:]),wins=sum(x>1e-9 for x in difcases),ties=sum(abs(x)<=1e-9 for x in difcases),losses=sum(x< -1e-9 for x in difcases))
        assert abs(fmean(difcases)-r['difference'])<1e-9 and r['wins']+r['losses']+r['ties']==20
        rows.append(r)
    means=read(loc/'comparison.json')['means']
    for m,a in zip(roles,['skill_s','skillopt','initial']):
        assert abs(fmean(r[a] for r in rows)-means[m]['set'])<1e-9
    with (loc/'groups.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    (loc/'groups.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False))
    print('set/opt and difference, block1, block2, wins-ties-losses')
    for r in rows:
        print(r['family'],r['size'],r['condition'],*[f'{r[k]:+.3f}' for k in ('skill_s','skillopt','difference','block1','block2')],r['wins'],r['ties'],r['losses'])
    print('totals',*[sum(r[k] for r in rows) for k in ('wins','ties','losses')])
    print('blocks agree',sum(r['block1']*r['block2']>1e-12 for r in rows))
if __name__=='__main__':make(sys.argv[1])
