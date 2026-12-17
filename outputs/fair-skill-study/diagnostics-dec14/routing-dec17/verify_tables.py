"""Independent standard-library check. Run from the extracted data directory with Python 3.10+."""
from pathlib import Path
from collections import defaultdict
from itertools import product
from statistics import fmean,stdev
import csv,json,math,sys
ROOT=Path(__file__).resolve().parent
def rows(key):
    with (ROOT/(key+'.csv')).open(encoding='utf-8',newline='')as file:return list(csv.DictReader(file))
def near(a,b):assert math.isclose(float(a),float(b),rel_tol=1e-10,abs_tol=1e-8),(a,b)
def key(row):return (row['start'],row['comparison'],int(row['seed']),row['method'])
def pair(values,idx):
    n=max(values)
    return fmean(v for j,v in enumerate(idx) if values[j]>=n-1e-9)
def main():
    assert __debug__
    panels=json.loads((ROOT/'panels.json').read_text())
    early=json.loads((ROOT/'early36'/'test-panel.json').read_text())
    all_cases=[i for split in panels.values()for family in split.values()for i in family]+early
    assert len(all_cases)==len({json.dumps([z['coordinates'],z.get('demands'),z.get('capacity')])for z in all_cases})==240
    selection=defaultdict(dict)
    for r in rows('selection'):
        p=key(r)+(r['family'],)
        loc=r['instance'],int(r['slot'])
        assert loc not in selection[p]
        selection[p][loc]=tuple(float(r['v'+k])for k in '123')
    points=defaultdict(dict)
    for r in rows('instances'):
        v=tuple(float(r['v'+k])for k in '123')
        near(fmean(v),r['mean'])
        j=key(r)+(r['family'],)
        loc=r['instance'],int(r['slot'])
        assert loc not in points[j]
        points[j][loc]=v
    assert len(points)==len(selection)==40 and set(points)==set(selection)
    groups={};nchecks=0
    for p,data in points.items():
        names=sorted(set(i for i,_ in data))
        assert len(names)==40 and len(data)==120
        assert set(names)=={v['id']for v in panels['test'][p[-1]]}
        known=[v['id']for v in panels['selection'][p[-1]]]
        assert len(selection[p])==36 and len(known)==12
        val=[fmean(v for i in known for v in selection[p][i,k])for k in (1,2,3)]
        for penalty in [-100,0]:
            vals=[[[penalty if v==-100 else v for v in data[name,k]]for name in names]for k in (1,2,3)]
            averaged=[list(map(fmean,sl))for sl in vals]
            fixed=max(map(fmean,averaged))
            chosen=fmean(max(triple)for triple in zip(*averaged))
            held=[];base=[]
            for i in range(3):
                seen=[[fmean(x for j,x in enumerate(y)if j!=i)for y in sl]for sl in vals]
                obs=[[y[i]for y in sl]for sl in vals]
                held.append(fmean(pair(pred,target)for pred,target in zip(zip(*seen),zip(*obs))))
                base.append(pair(list(map(fmean,seen)),list(map(fmean,obs))))
            groups[p+(penalty,)]=dict(set=chosen,fixed=fixed,gain=chosen-fixed,held_set=fmean(held),
                held_fixed=fmean(base),held_gain=fmean(held)-fmean(base),blind=pair(val,list(map(fmean,averaged))),
                failures=sum(v==-100 for triplet in data.values()for v in triplet))
    scores=rows('scores')
    assert len(scores)==120 and len({key(r)+(r['penalty'],r['family']) for r in scores})==120
    for row in scores:
        p=key(row);pen=int(row['penalty'])
        tasks=['tsp','cvrp'] if row['family']=='all'else [row['family']]
        for name in ['set','fixed','gain','held_set','held_fixed','held_gain','blind']:
            near(row[name],fmean(groups[p+(task,pen)][name]for task in tasks));nchecks+=1
        near(row['failures'],sum(groups[p+(task,pen)]['failures']for task in tasks))
    contrasts=rows('contrasts')
    assert len(contrasts)==192
    for comp in contrasts:
        g=[r for r in scores if all(r[j]==comp[j] for j in ['start','comparison','family','penalty'])]
        pairs=sorted({int(r['seed']) for r in g})
        assert pairs==([91801,91802,91803]if comp['comparison']=='equal'else [91802,91803])
        u={(int(z['seed']),z['method']):float(z[comp['metric']]) for z in g}
        diff=[u[i,'set']-u[i,'opt']for i in pairs]
        near(comp['skill_s'],fmean(u[i,'set'] for i in pairs))
        near(comp['skillopt'],fmean(u[i,'opt'] for i in pairs))
        near(comp['difference'],fmean(diff));near(comp['sd'],stdev(diff))
        near(comp['wins'],sum(v>1e-9 for v in diff));near(comp['losses'],sum(v< -1e-9 for v in diff))
        near(comp['ties'],sum(abs(v)<=1e-9 for v in diff))
    b=rows('budgets')
    assert len(b)==20
    for row in b:
        k=key(row);start,scope,seed,m=k
        near(sum(int(row[v])for v in ('inner_in','inner_out','writer_in','writer_out')),row['tokens'])
        near(int(row['actual'])*40,row['inner_calls'])
        assert int(row['actual'])<=int(row['opportunities']) and int(row['test_calls'])==360
        if scope=='equal':assert int(row['opportunities'])==189
        else:
            assert seed in (91802,91803)
            match=json.loads((ROOT/'budget'/str(seed)/(start+'.json')).read_text())
            chosen=min(match['trace'],key=lambda x:(abs(x[1]-match['goal']),x[0]))
            if match['observed']==m:
                near(chosen[1],row['tokens']);near(chosen[0],row['blocks'])
            else:near(match['goal'],row['tokens'])
    spec=rows('specialists')
    assert len(spec)==144
    for r in spec:
        if r['comparison']=='early':
            folder=ROOT/'early36'/r['start']
            ref=json.loads((folder/'freeze.json').read_text())['refs'][r['method']]
            info=json.loads((folder/'readout.json').read_text())['results']
            fam=r['family']
            names=[i['id']for i in early if i['family']==fam]
            t={(name,j):[info[z]['results'][fam]['scores'][i]for z in tr]for i,name in enumerate(names)for j,tr in enumerate(ref,1)}
        else:
            t=points[key(r)+(r['family'],)]
            names=sorted(set(i for i,_ in t))
        k=int(r['slot']);other=set((1,2,3))-{k}
        slot=[fmean(t[i,k])for i in names]
        alt=[max(fmean(t[i,j])for j in other)for i in names]
        original=fmean(map(max,zip(slot,alt)))
        near(r['mean'],fmean(slot));near(r['without'],fmean(alt));near(r['change'],original-fmean(alt))
        certain={i for i in names if min(t[i,k])>max(max(t[i,j])for j in other)+1e-9}
        assert certain==set(r['combination_ids'].split())
        near(r['all_combinations_clean'],sum(all(min(t[i,j])> -100 for j in (1,2,3))for i in certain))
    vectors=defaultdict(dict)
    names=[f'{t}{k:02d}'for k in range(1,13)for t in ('tsp','cvrp')]
    for r in rows('training_vectors'):
        group=(r['seed'],r['start'],r['method'],int(r['opportunities']))
        loc=int(r['slot']),int(r['draw'])
        assert loc not in vectors[group]
        vectors[group][loc]=tuple(float(r[k])for k in names)
    trace=rows('training')
    assert len(trace)>=252 and len(vectors)==len(trace)+6
    def best(v):return fmean(max(x)for x in zip(*v,strict=True))
    for r in trace:
        seed,mode,m,n=r['seed'],r['start'],r['method'],int(r['opportunities'])
        single=vectors[seed,mode,'S0',3]
        near(r['shared_start'],fmean(map(fmean,single.values())))
        near(r['shared_best_of_three'],best(single.values()))
        v=vectors[seed,mode,m,n]
        c=3 if m=='set'else 1
        assert len(v)==3*c
        by_slot=[[v[j,k]for k in range(1,c+1)]for j in (1,2,3)]
        one_per=[best(z)for z in product(*by_slot)]
        near(r['selection'],best([list(map(fmean,zip(*g)))for g in by_slot]))
        near(r['one_program_mean'],fmean(one_per))
        near(r['one_program_min'],min(one_per));near(r['one_program_max'],max(one_per))
        if (seed,mode,m,n)==('91801','simple','set',72):
            choices=[max(range(3),key=lambda j:fmean(x[i]for x in by_slot[j]))for i in range(24)]
            selected=[[x[i]for x in by_slot[j]]for i,j in enumerate(choices)]
            assert all(v>-100 for row in selected for v in row)
            savings=fmean(100*(1-100/(100+v))for row in selected for v in row)
            assert round(savings,2)==5.71 and round(float(r['selection']),2)==6.86
            assert [round(fmean(map(fmean,selected[k::2])),2)for k in (0,1)]==[5.72,7.99]
    print(f'Passed {nchecks} score, {len(contrasts)} paired contrast, {len(spec)} contribution, {len(trace)} checkpoint and {len(b)} budget checks.')
if __name__=='__main__':main()
