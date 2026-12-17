"""Exploratory replay only. Commit two full-set choices using training traces; no inference.
Use standard Python and saved files only. The old scores are known to the author.
Run from study/ after restoring the base and replication zips to separate folders.
"""
import json,sys,statistics,math
from pathlib import Path
from itertools import product
root=Path(__file__).resolve().parent.parent
family=['tsp','cvrp','bp']
read=lambda f:json.loads(f.read_text())
mean=statistics.fmean
def cover(team,k):
    rows=[max(x) for x in zip(*(m[k] for m in team),strict=True)]
    return [mean(rows[i::3]) for i in range(3)]
def dif(a,b):return [x-y for x,y in zip(a,b,strict=True)]
def safe(d):return min(d)>=-1e-9 and max(d)>1e-9
def train_only(original,final):
    # All proposals here are full, pre-existing texts. No change to any edit.
    delta={k:dif(cover(final,k),cover(original,k)) for k in ['design_both','selection']}
    # Conservative alternative: require evidence on both parts of the training data.
    gate=safe(delta['selection'])
    strict=gate and safe(delta['design_both'])
    return {'training_change':delta,'accept':gate,'both':strict}
def read_training(p,arm,seed):
    path=p/f'seed-{seed}'
    if arm!='mechanism':path=path/'set'
    s=read(path/'state.json')['members']; start=s[:3];f=read(path/'final.json')['docs']
    assert len(f)==len(start)==3
    return start,f,dict(final=[m['id'] for m in f],**train_only(start,f))
def replay(name):
    p=root/(name+'-study');data=root/'forward-study' if name=='mechanism' else p
    arm='mechanism' if name=='mechanism' else 'set'
    first=701 if name=='confirm' else 501
    seeds=[first+i for i in [0,1,2,100,101,102]]
    for key in ('design','selection'):
        assert [t['family'] for t in read(root/'instances.json')[key]]==family*(28 if key=='design' else 12)
    choices={s:read_training(p,arm,s) for s in seeds}
    # Evaluation happens after *all* choices for the study are made.
    summary=read(p/'comparison.json')
    result={}
    for s,(starters,chosen,rec) in choices.items():
        cohort=f'cohort-{s//100*100+1}'
        for source,key,texts in [(p,arm,chosen),(data,'initial',starters)]:
            frozen=read(source/cohort/'frozen.json')['docs'][key][str(s)]
            assert sorted(frozen)==sorted(m['skill'] for m in texts)
        curr={k:summary['by_seed'][k][str(s)] for k in ['initial','native',arm]}
        rec['test_change']=dif([curr[arm][k] for k in family],[curr['initial'][k] for k in family])
        rec['scores']={k:curr[a] for k,a in [('initial','initial'),('native','native'),('original',arm),('selection_gate',arm if rec['accept'] else 'initial'),('both_gate',arm if rec['both'] else 'initial')]}
        result[str(s)]=rec
    averages={method:{v:mean(rec['scores'][method][v] for rec in result.values()) for v in ['set','within','redraw',*family]} for method in rec['scores']}
    return dict(results=result,means=averages)
if __name__=='__main__':
    out={k:replay(k) for k in ['forward','mechanism','confirm']}
    for k,obj in out.items():
        print(k,[s for s,i in obj['results'].items() if i['accept']],[s for s,i in obj['results'].items() if i['both']])
        for m,v in obj['means'].items():print(m,*[round(t,4) for t in v.values()])
    (root/'reading/protected-choice.json').write_text(json.dumps(out,indent=1))
