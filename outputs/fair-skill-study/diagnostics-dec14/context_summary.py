"""Summarize matched, equal-seed rescue experiments. No requests or candidate-code execution."""
from pathlib import Path
from statistics import mean,fmean
import json,itertools,collections,shutil
D=Path(__file__).resolve().parent
C=D/'revision-context'
def read(p):return json.loads(p.read_text())
def summarize():
    plan=read(C/'plan.json')
    assert read(C/'finished.json')['calls']==plan['expected']
    metrics=['recovered','design','fresh','failures','exact_earlier','exact_last','fresh_above_old','design_same_rule']
    arms=plan['arms']
    details={}
    for uid,t in plan['histories'].items():
        z=read(D/'pilot'/(uid+'.json'))
        v=read(C/'prior'/(uid+'.json'))
        b=z[t['best']-1]['design'];old=mean(b);last=mean(z[t['draft']-1]['design'])
        assert old-last>=1 and -100 not in b
        by=collections.defaultdict(list)
        for rep in plan['reps']:
            seed=set()
            for k in arms:
                r=read(C/'cells'/uid/f'{rep}-{k}.json')
                seed.add(r['seed'])
                assert (r['history'],r['condition'],r['rep'])==(uid,k,rep)
                assert len(r['design'])==28 and len(r['selection'])==12
                means=mean(r['design']),mean(r['selection'])
                by[k].append(dict(recovered=int(-100 not in r['design']and means[0]>=old-1.e-8),design=means[0],fresh=means[1],
                  failures=int(-100 in r['design']),exact_earlier=int(r['exact_earlier']),exact_last=int(r['exact_last']),
                  fresh_above_old=int(-100 not in r['selection']and means[1]>=mean(v['best'])-1e-8),design_same_rule=int(r['design']==b)))
            assert len(seed)==1
        details[uid]={a:{m:fmean(cell[m] for cell in vals)for m in metrics}for a,vals in by.items()}
    result={}
    for group in ['all','tsp','cvrp','bp','strict','flex','minimal','simple',*map(str,range(91401,91406))]:
        g={u:q for u,q in details.items()if group=='all'or group in u}
        n=len(g)
        if not n:continue
        averages={a:{m:fmean(q[a][m]for q in g.values())for m in metrics}for a in arms}
        pairs={}
        for a,b in [('role','original'),('history','original'),('both','original'),('both','history')]:
            delta=[q[a]['recovered']-q[b]['recovered'] for q in g.values()]
            pairs[a+'-'+b]=dict(difference=fmean(delta),better=sum(x>0 for x in delta),tie=delta.count(0),worse=sum(x<0 for x in delta))
        result[group]=dict(histories=n,means=averages,paired=pairs)
        print(group,n,[round(averages[a]['recovered']*2*n)for a in arms], [round(averages[a]['fresh'],2)for a in arms])
    costs=collections.defaultdict(list)
    for line in (D/'usage.jsonl').read_bytes().splitlines(keepends=True):
        if not line.endswith(b'\n'):continue
        u=json.loads(line)
        if u['path'].startswith('requests/context/'):
            k=Path(u['path']).stem
            costs[k].append(u['input_tokens']+u['output_tokens'])
    assert all(len(costs[a])==120 for a in arms)
    if shutil.disk_usage(D).free>40.25*2**30:
        (C/'summary.json').write_text(json.dumps(dict(summary=result,tokens={k:sum(v)for k,v in costs.items()}),indent=1))
    print('full',result['all']['means'],result['all']['paired'])
if __name__=='__main__':summarize()
