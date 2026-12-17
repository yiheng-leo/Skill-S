"""Independent numerical, selection, prefix, and cost checks for the within-method depth study."""
import csv,sys,itertools,json,hashlib
from pathlib import Path
from statistics import fmean
from unittest.mock import patch
import depth_study as d
import scoring,probe_summary as ps
from trial import c,env,st,read,CONF,home,HERE,ROLE,metrics_abc as met
import numpy as np
PAIRS=[('training','4-36-2','2-36-2'),('equal_code','4-18-2','2-36-2'),('extra_outer','4-36-2','4-18-2'),
       ('test_short','2-36-4','2-36-2'),('test_long','4-36-4','4-36-2'),('training_deep_test','4-36-4','2-36-4')]
def resolve(s,tag):
    f=d.root(s)/'requests'/(tag+'.json')
    return d.root(s)if f.is_file()else home(s)
def train_check(s,mode,root,chosen):
    data=read(root/'fit/state.json') if mode==4 else d.t.state(s,chosen)
    assert len(data['members'])==18 and len(data['rounds'])==6 and data['members'][0]['skill']==c.S0
    old=[];h=d.prop.Env(s,chosen)
    for g in range(6):
        n=3*g
        for i in range(n,n+3):
            member=data['members'][i]
            if not i:continue
            tag=f'set/{s}/{i:02d}'
            assert member['proposal_tag']==tag+'/propose'
            def offline(key,body,seed,system,temp,lim,**kwargs):
                origin=resolve(s,key)if mode==4 else home(s)
                saved=read(origin/'requests'/(key+'.json'))
                assert saved['request']==d.req(seed,system,body,temp,lim)
                return (saved['completion']['choices'][0]['message'].get('content')or'').strip()
            with patch.object(c.inner,'call',offline):
                op,ids,text=d.prop.candidate(h,tag,s,c.S0,i,old,data['members'][:i])
            assert (op,ids,text)==(member['operator'],member['parents'],member['skill'])
        step=st._snapshot(g,old,data['members'][n:n+3])
        assert step==data['rounds'][g]
        old=[next(v for v in data['members']if v['id']==x)for x in step['ids']]
    return data
def audit(s):
    root=d.root(s)
    sig=d.signed(s);assert read(root/'design.json')==sig
    ch=sig['chosen'];docs=d.exports(s)
    assert docs==read(root/'frozen.json')
    refs,jobs,lim=d.program_plan(s,docs)
    assert read(root/'done.json')==dict(seed=s,refs=refs,limits=lim,panel=env.digest(d.t.panel(s)))
    ledgers={p:ps.ledger(p)for p in (root,home(s))}
    owned=set()
    def read_call(tag,owner,basket):
        path='requests/'+tag+'.json'
        job=read(owner/path)
        size=job['completion']['usage']
        charge=ledgers[owner][path]
        assert size['prompt_tokens']==charge['input_tokens']and size['completion_tokens']==charge['output_tokens']
        assert job['signature']==hashlib.sha256(json.dumps(job['request'],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        if owner==root:owned.add(path)
        assert path not in basket
        basket[path]=charge
        return job
    def verify(basket,role,depth,tag,j,txt):
        old=(role=='train'and depth==2)
        out=read(d.t.record(s,tag)if old else d.bundle(s,tag,depth))
        assert tag==out['tag']==f'impl/{role}/{s}/{j:03d}/'+env.digest(txt)[:24] and txt==out['skill']
        for i,f in enumerate(met.F):
            trials=out['trials'][f]
            assert len(trials)==depth
            for n,candidate in enumerate(trials,1):
                path=f'{tag}/inner/{f}/{n}'
                entry=read_call(path,home(s)if old else resolve(s,path),basket)
                expect=d.req(c.x.evalseed(s,role,j,f,n),d.CODE,c.inner.prompt(txt,f,trials[n-2]if n>1 else None),.7,2200)
                assert entry['request']==expect
                answer=entry['completion']['choices'][0]['message'].get('content')or''
                assert candidate['iteration']==n and candidate['source']==env.strip_fence(answer.strip())
            best=min(trials,key=lambda z:(z['design'].count(-100),-fmean(z['design']),z['iteration']))
            assert best['iteration']==out['selected'][f]
            assert out['design'][i::3]==best['design']
            assert out['sources'][f]==(best['source']if max(best['design'])>-100 else '')
        return out
    env.evaluation.TASKS=d.t.interface(True)
    sets={i:train_check(s,i,root,ch)for i in (2,4)}
    rows=[];trajectories=[];extra=[]
    for dep,hist in sets.items():
        for block in hist['rounds']:
            v=[hist['members'][int(j[1:])-1]for j in block['ids']]
            obs=np.array([r['observations']for r in v])[:,:,84:].mean(1)
            val=float(obs.max(0).mean())
            # Selection can contain duplicate fillers. The original summary counts core members.
            trajectories.append(dict(seed=s,depth=dep,budget=block['budget'],selection=val,
                                    core_selection=block['selection'],members=block['distinct_count']))
    for k,dep,budget,count in d.DESIGN:
        train={};test={}
        hist=sets[dep]
        assert docs[k]==hist['rounds'][budget//6-1]['texts']
        for i,m in enumerate(hist['members'][:budget//2]):
            if i:
                path=f"ops/{ch}/{s}/0/"+m['proposal_tag']
                read_call(path,resolve(s,path)if dep==4 else home(s),train)
            for q,tag in enumerate(m['cache_tags']):
                out=verify(train,'train',dep,tag,2*i+q,m['skill'])
                assert m['observations'][q]==out['design']+out['selection']
        assert len(train)==budget*dep*3+budget//2-1
        scores={};sel={}
        for a,row in enumerate(refs[k]):
            for j,tag in enumerate(row):
                out=verify(test,ROLE,count,tag,*jobs[tag])
                result=read(d.scored(s,tag,count))
                assert result['stamp']==env.digest(out)and result['k']==count and result['tag']==tag
                scores[tag]=result['scores'];sel[tag]=out['selection']
                if count!=4:continue
                base=read(d.bundle(s,tag,2))
                test2=read(d.scored(s,tag,2))['scores']
                for l,f in enumerate(met.F):
                    assert out['trials'][f][:2]==base['trials'][f]
                    before=base['selected'][f];after=out['selected'][f]
                    assert after==before or after>2
                    x=fmean(test2[40*l:40*l+40]);y=fmean(scores[tag][40*l:40*l+40])
                    if after==before:assert abs(y-x)<1e-8
                    extra.append(dict(seed=s,train=dep,slot=a+1,draw=j+1,problem=f,h2=before,h4=after,
                          late=int(after>2),improves=int(y>x+1e-8),declines=int(y<x-1e-8),test2=x,test4=y))
        assert len(test)==27*count
        x,w=[np.array([[h[tag] for tag in g]for g in refs[k]])for h in (scores,sel)]
        result,fams=met.evaluate(x,w)
        fees={f+'_tokens':ps.tokens(values,values)['total_tokens']for f,values in [('train',train),('test',test)]}
        fees.update(train_calls=len(train),test_calls=len(test),drafts=budget*dep*3)
        row=dict(seed=s,method=k,**result,**fees,**{n+'_set':v[0]['set']for n,v in zip(met.F,fams)})
        if k=='2-36-2':
            cohort=next(r for r in csv.DictReader((HERE/'tables/confirm_seeds.csv').open())if int(r['seed'])==s and r['method']==ch)
            for key in (*met.KEYS,'train_tokens','test_tokens','train_calls','test_calls'):
                assert abs(float(cohort[key])-row[key])<1e-7,key
        rows.append(row)
    assert len(extra)==54 and set(ledgers[root])==owned
    phys=dict(seed=s,**ps.tokens(owned,ledgers[root]))
    assert phys['calls']<=665
    return rows,trajectories,extra,phys
def paired(rows,ids):
    res=[]
    keys=[*met.KEYS,'train_tokens','test_tokens','tsp_set','cvrp_set','bp_set']
    vals={(v['seed'],v['method']):v for v in rows}
    for label,a,b in PAIRS:
        for k in keys:
            z=[vals[s,a][k]-vals[s,b][k]for s in ids]
            res.append(dict(label=label,metric=k,first=a,second=b,**met.paired(z)))
    for k in keys:
        z=[vals[s,'4-36-4'][k]-vals[s,'4-36-2'][k]-vals[s,'2-36-4'][k]+vals[s,'2-36-2'][k]for s in ids]
        res.append(dict(label='interaction',metric=k,first='test_long',second='test_short',**met.paired(z)))
    return res
def report():
    ids=[s for s in CONF if (d.root(s)/'done.json').exists()]
    if '--final'in sys.argv:assert ids==list(CONF)
    if not ids:return
    rows=[];paths=[];extra=[];usage=[]
    for s in ids:
        a,b,cases,p=audit(s)
        rows+=a;paths+=b;extra+=cases;usage.append(p)
    summary=list(scoring.subsets(rows,('method',)))
    pairs=paired(rows,ids)
    for key,table in dict(seeds=rows,summary=summary,pairs=pairs,physical=usage,trajectories=paths,programs=extra).items():
        scoring.out('depth_'+key,table)
    for z in summary:print(z['method'],*[round(z[v],3)for v in ('set','gain','held_gain')])
if __name__=='__main__':report()

