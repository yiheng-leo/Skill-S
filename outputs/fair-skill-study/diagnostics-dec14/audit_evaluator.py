"""Rerun selected programs without the score cache. No model access."""
from inner import *
import inspect
def test():
    bad=['def select_next_node(current,depot,unvisited,distances):\n    return max(unvisited,key=lambda i:distances[current][i])',
         'def select_next_node(current,depot,unvisited,capacity_left,demands,distances):\n    return max(unvisited,key=lambda i:distances[current][i])',
         'def score(item,bins):\n    return list(range(len(bins)))']
    result=[]
    for i,f in enumerate(F):
        ref=env.evaluation.REFERENCES[f]
        doc=inspect.getsource(ref).replace('def '+ref.__name__+'(', 'def '+env.evaluation.ENTRY[f]+'(')
        def score(src,sp):
            health()
            results=env.execute(src,env.CASES[sp][i::3])
            return [100*(v/r['cost']-1) if 'cost' in r else -100 for v,r in zip(env.REFS[sp][i::3],results,strict=True)]
        row=dict(problem=f,control=st.mean(score(doc,'selection')),bad=st.mean(score(bad[i],'selection')),rerun=[])
        for a in skills:
            traces=read(D/'pilot'/'91401'/a/(f+'.json'))[:2]
            win=traces[traces[-1]['kept']-1]
            source=win['source']
            design=score(source,'design')
            select=score(source,'selection')
            row['rerun'].append(dict(label=a,source=env.digest(source),design_matches=sum(abs(a-b)<1e-8 for a,b in zip(design,win['design'],strict=True)),
               selection_matches=sum(abs(a-b)<1e-8 for a,b in zip(select,traces[-1]['selection'],strict=True)),
               train_failures=design.count(-100),selection_failures=select.count(-100)))
        print(f,row['control'],row['bad'],sum(z['design_matches']+z['selection_matches'] for z in row['rerun']),flush=True)
        result.append(row)
    save(D/'rerun-scores.json',result)
if __name__=='__main__':test()
