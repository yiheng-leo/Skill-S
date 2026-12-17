"""Build a numerical record of the training plots without disclosing skill content.
Supports a pilot on completed seeds before a full build. No model or generated code is run.
"""
from hashlib import sha256
import csv
import trial as t
import blind
import replay_abc as rp
from trial import c,home,read
def digest(x):
    return sha256(x.encode('utf8')).hexdigest()
def export(stages,partial=False):
    observations={}; paths=[]; decisions=[]; cached={}
    def identify(seed,tag,abc=False,expected=None):
        assert tag.startswith('impl/train/'+str(seed)+'/')
        path=c.cached(seed,tag)if abc else t.record(seed,tag)
        uid=digest(str(seed)+'\n'+tag)[:24]
        if uid not in observations:
            o=read(path)
            assert o['tag']==tag
            assert len(o['design'])==84 and len(o['selection'])==36
            obs=dict(seed=seed,skill_sha=digest(o['skill']),design=o['design'],selection=o['selection'])
            observations[uid]=obs
            cached[uid]=path
        assert cached[uid]==path and observations[uid]['seed']==seed
        if expected is not None:assert observations[uid]['skill_sha']==digest(expected)
        if abc and 'progress'not in observations[uid]:
            extra=rp.lookup(seed,tag)
            assert extra is not None and len(extra['scores'])==120
            observations[uid]['progress']=extra['scores']
        return uid
    if 'abc'in stages:
        with (c.HERE/'tables'/'paths.csv').open()as f:
            for v in csv.DictReader(f):
                s=int(v['seed']);m=v['method'];h=int(v['horizon']);b=int(v['budget'])
                u=[identify(s,f'impl/train/{s}/'+key,True) for key in v['retained_keys'].split('|')]
                n=1 if m=='opt'else 2
                assert len(u)==3*n and len(set(u))==3*n
                paths.append(['abc',s,m,h,b,[u[i:i+n]for i in range(0,len(u),n)]])
    for stage,ss in [('dev',t.DEV),('confirm',t.CONF)]:
        if stage not in stages:continue
        for s in ss:
            if partial and not (home(s)/'end.json').exists():continue
            for m in t.plan(s)[1:]:
                if m in ('opt','informed'):
                    h=[read((c.optpath(s,36,i)if m=='opt'else home(s)/m/str(i))/'history.json')for i in range(3)]
                    assert all(len(z)==12 for z in h)
                    for a in range(12):
                        ids=[[identify(s,z[a]['tag'],expected=z[a]['skill'])]for z in h]
                        for group,hist in zip(ids,h):
                            assert observations[group[0]]['selection']==hist[a]['selection']
                        paths.append([stage,s,m,36,(a+1)*3,ids])
                    continue
                state=t.state(s,m)
                # Use only the 36-opportunity prefix for each new comparison.
                seen={}
                for g,row in enumerate(state['rounds'][:6]):
                    new=[]
                    for w in state['members'][3*g:3*g+3]:
                        ids=[identify(s,x,expected=w['skill'])for x in w['cache_tags']]
                        for x,y in zip(ids,w['observations']):
                            assert observations[x]['design']+observations[x]['selection']==y
                        seen[w['id']]=ids
                        new.append([w['id'],w['operator'],ids])
                    keep=row['ids']
                    decisions.append([stage,s,m,g,new,keep,row['merit']])
                    paths.append([stage,s,m,36,6*(g+1),[seen[k]for k in keep]])
    prewrite=[]
    if 'confirm' in stages:
        for s in t.CONF:
            if partial and not (home(s)/'end.json').exists():continue
            decisions_before_code=read(home(s)/'retrieval.json')['weights']
            doc=read(home(s)/'frozen.json')['docs']
            for m,labels in doc.items():
                selected=blind.archive_scores(s,m,labels,t)[:,0,:].tolist()
                prewrite.append(dict(seed=s,method=m,first=selected,hashes=list(map(digest,labels)),
                    family=decisions_before_code[m]['one_family'],near=decisions_before_code[m]['one_near']))
    return dict(records=observations,curves=paths,choices=decisions,prewrite=prewrite)

