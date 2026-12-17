"""Exploratory validation-based routing after code generation. No test outcomes imported."""
from common import *
from route_training import features,knn,scores,best

def program_routes(arm,s):
    inputs=read(BASE/'instances.json')['cases']
    selection=env.CASES['selection']
    allrows=[]
    for j,g in enumerate(mapping(arm,s)):
        docs=[read(ROOT/'records'/(t+'.json'))for t in g]
        assert all(r['skill']==bundle(arm,s)[j] and len(r['selection'])==36 for r in docs)
        allrows.append([d['selection']for d in docs])
    predictions=[]
    for rep in [None,0,1,2]:
        val=[list(map(fmean,zip(*member)))if rep is None else member[rep]for member in allrows]
        rows=list(zip(*val))
        result={'family':[],'local':[]}
        for j,fam in enumerate(env.FAMILIES):
            X=[features(c)for c in selection[j::3]]
            Y=rows[j::3]; assert len(X)==len(Y)==12
            mean=scores(Y);fix=best(mean)
            for obs in inputs[40*j:40*j+40]:
                assert obs['family']==fam
                result['family'].append(fix)
                result['local'].append(knn(X,Y,features(obs),mean))
        predictions.append(result)
    lock(HERE/'program_routes'/arm/f'{s}.json',dict(choices=predictions[0],draws=predictions[1:],
         inputhash=digest(allrows),texts=digest(bundle(arm,s))))

if __name__=='__main__':
    for a in ARMS:
        for s in SEEDS:
            if a not in ARMS[:2]and not (HERE/'trained'/a/f'{s}.json').is_file():continue
            if all((ROOT/'records'/(t+'.json')).exists()for g in mapping(a,s)for t in g):
                program_routes(a,s)

