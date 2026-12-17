"""Offline support for verifying the no-feedback control. No generated Python is run."""
import hashlib
import numpy as np
import trial as t
from trial import env,read,HERE
import blind

def digest(txt):
    return hashlib.sha256(txt.encode('utf-8')).hexdigest()

def collect(seeds):
    training={};programs=[];policies=[]
    for s in seeds:
        p=HERE/'independent'/str(s)
        def lookup(tag):
            alt=[x for x in (p/(tag+'.json'),t.record(s,tag)) if x.exists()]
            assert len(alt)==1
            return read(alt[0])
        saved=read(p/'created/state.json')
        docs=read(p/'frozen.json')
        assert docs['independent']==saved['rounds'][-1]['texts']
        candidates={};by_id={}
        records={}
        for i,m in enumerate(saved['members']):
            name=m['id'];rec=[]
            assert name==f's{i+1:02d}' and m['operator']==('initial'if i==0 else'independent')
            for j,tag in enumerate(m['cache_tags']):
                assert tag.startswith(f'impl/train/{s}/{2*i+j:03d}/')
                code=lookup(tag)
                assert code['tag']==tag and code['skill']==m['skill']
                assert code['design']+code['selection']==m['observations'][j]
                rec.append(2*i+j)
                records[str(2*i+j)]=dict(skill_sha=digest(code['skill']),
                                           design=code['design'],selection=code['selection'])
            assert len(rec)==2
            candidates[name]=list(map(str,rec))
            by_id[name]=m
        rounds=[[r['ids'],r['merit']]for r in saved['rounds']]
        assert len(rounds)==6 and len(candidates)==18
        training[str(s)]=dict(candidates=candidates,records=records,rounds=rounds)
        slots=rounds[-1][0]
        # Exploratory post-training diagnostic. Use only the original training decisions
        # and visible attributes to reconstruct the same rule on this extra control.
        vals=np.array([by_id[u]['observations'][0][84:] for u in slots])
        valcases=env.CASES['selection'];testcases=t.panel(s)
        policy=[blind.weights(valcases[k::3],testcases[40*k:40*(k+1)],vals[:,k::3]) for k in range(3)]
        refs=t.draw_keys(s,docs)[0]
        assert refs==read(p/'done.json')['refs']
        for m,grid in refs.items():
            x=np.empty((3,3,120))
            for slot,group in enumerate(grid):
                for draw,tag in enumerate(group):
                    imp=lookup(tag);obs=read(p/'scored'/(env.digest(tag)+'.json'))
                    assert imp['skill']==docs[m][slot] and imp['tag']==obs['tag']==tag
                    assert obs['stamp']==env.digest(imp) and imp['selection']==obs['selection']
                    x[slot,draw]=obs['scores']
                    for k,f in enumerate(t.metrics_abc.F):
                        row=dict(seed=s,method=m,problem=f,slot=slot+1,draw=draw+1,
                              skill_sha=digest(imp['skill']),code_sha=env.digest(imp['sources'][f]))
                        row.update({f'val_{z+1:02d}':y for z,y in enumerate(imp['selection'][k::3])})
                        row.update({f'test_{z+1:02d}':y for z,y in enumerate(obs['scores'][k*40:k*40+40])})
                        programs.append(row)
            if m=='independent':
                w={a:np.concatenate([v[a]for v in policy],axis=1)for a in ('family','near')}
                policies.append(dict(seed=s,**blind.evaluate(w,x)))
    return training,programs,policies

