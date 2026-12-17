"""Second, paired, interleaved readout of the six existing SkillOpt outputs."""
import os,sys,json,random,csv,hashlib,statistics as st,subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import trial as t, readout, scoring, probe_summary as ps
from trial import c,env,HERE,read,lock,write,metrics_abc as met
import numpy as np
ROOT=HERE/'rewrite-check'
ROLE='stability_repeat'
CONDITIONS=('original','clarified')
CODE='Write a deterministic compact Python heuristic.'
def folder(s,m):
    assert s in c.SEEDS and m in CONDITIONS
    return ROOT/m/str(s)
def guard():
    if (ROOT/'STOP').exists():raise RuntimeError('Paused')
    t.guard()
def design(s):
    old=read(c.base(s)/'locked/b36.json')
    docs=old['docs']['opt']
    refs,pairs=readout.names(s,{'opt':docs})
    orig=read(c.base(s)/'test/b36.json')['refs']['opt']
    assert refs['opt']==orig and len(pairs)==9
    newid=lambda v:v.replace('/abc_readout/','/'+ROLE+'/')
    refs=[[newid(v) for v in line]for line in orig]
    seq=sorted(pairs);random.Random(497314+s).shuffle(seq)
    steps=[]
    for i,k in enumerate(seq):
        j,txt=pairs[k]
        args=CONDITIONS if (i+c.SEEDS.index(s))%2==0 else CONDITIONS[::-1]
        for m in args:steps.append((m,newid(k),j,txt))
    return refs,steps
def contract():
    v=t.verify()
    steps=[design(s)for s in c.SEEDS]
    assert sum(rows[j][0]=='original'for _,rows in steps for j in range(0,18,2))==27
    orig={c.x.evalseed(s,'abc_readout',j,f,n)for s in c.SEEDS for j in range(9)for f in met.F for n in (1,2)}
    new={c.x.evalseed(s,ROLE,j,f,n)for s in c.SEEDS for j in range(9)for f in met.F for n in (1,2)}
    assert orig.isdisjoint(new)
    return dict(main=env.digest(v),code=c.sha(Path(__file__)),protocol=c.sha(HERE/'rewrite-check.md'),
       data=env.digest(steps),hold=env.digest(c.panel()),previous=c.sha(HERE/'tables/rules_seeds.csv'),max_calls=648)
class Gateway(c.cityu.Gateway):
    def request(self,payload,path,kind,arm):
        rel=path.relative_to(self.run_dir).parts
        assert rel[:4]==('requests','impl',ROLE,self.run_dir.name)
        return super().request(payload,path,kind,'stability-'+self.run_dir.parent.name+'-'+self.run_dir.name+'/readout')
def inputs(s,m):
    root=folder(s,m)
    c.inner.D=c.x.D=root
    c.inner.health=c.x.health=guard
    guard()
    env.evaluation.TASKS=t.interface(m=='clarified')
    return root
def run(s):
    sig=contract()
    assert read(ROOT/'lock.json')==sig
    refs,plan=design(s)
    for m in CONDITIONS:folder(s,m).mkdir(exist_ok=True,parents=True)
    with c._lock_file(ROOT/f'{s}.lock'):
        gates={}
        for m in CONDITIONS:
            root=inputs(s,m)
            gates[m]=Gateway(root)
        for i,(m,tag,j,doc)in enumerate(plan):
            root=inputs(s,m)
            env._GW=gates[m]
            out=c.BASEIMPL(s,ROLE,j,doc)
            assert tag==out['tag'] and doc==out['skill']
            if i%4==3:print(s,i+1,'of 18',flush=True)
        panel=c.panel()
        for m,tag,j,doc in plan:
            root=inputs(s,m)
            record=read(root/(tag+'.json'))
            path=root/'cases'/(env.digest(tag)+'.json')
            if path.exists():continue
            trials,fail=c.assess.score_draw(record['sources'],panel,env,output=ROOT/'evaluation')
            assert len(trials)==120 and len(fail)==trials.count(-100)
            lock(path,dict(tag=tag,stamp=env.digest(record),scores=trials,failed=fail))
        for m in CONDITIONS:lock(folder(s,m)/'done.json',dict(seed=s,version=m,refs=refs,study=env.digest(sig)))
def arm(s,m,refs,plan,sig):
    root=folder(s,m)
    assert read(root/'done.json')==dict(seed=s,version=m,refs=refs,study=env.digest(sig))
    ledger=ps.ledger(root)
    touched=set();scores={};val={}
    env.evaluation.TASKS=t.interface(m=='clarified')
    for who,tag,j,text in plan:
        if who!=m:continue
        v=read(root/(tag+'.json'))
        assert v['skill']==text and v['tag']==tag
        for k,f in enumerate(met.F):
            attempts=v['trials'][f]
            assert len(attempts)==2
            for n,ob in enumerate(attempts,1):
                key='requests/'+tag+'/inner/'+f+'/'+str(n)+'.json'
                num=c.x.evalseed(s,ROLE,j,f,n)
                body=c.inner.prompt(text,f,attempts[0]if n==2 else None)
                req=dict(model=env.MODEL,messages=[dict(role='system',content=CODE),dict(role='user',content=body)],
                         temperature=.7,seed=num,user='fair-study-'+str(num),max_tokens=2200)
                pair=read(root/key)
                assert key not in touched and pair['request']==req
                assert pair['signature']==hashlib.sha256(json.dumps(req,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
                touched.add(key)
                success=pair['completion']
                source=(success['choices'][0]['message'].get('content')or'').strip()
                assert env.strip_fence(source)==ob['source'] and ob['iteration']==n
                assert success['usage']['prompt_tokens']==ledger[key]['input_tokens']
                assert success['usage']['completion_tokens']==ledger[key]['output_tokens']
            keep=min(attempts,key=lambda z:(z['design'].count(-100),-st.fmean(z['design']),z['iteration']))
            assert keep['iteration']==v['selected'][f]and keep['design']==v['design'][k::3]
            assert v['sources'][f]==(keep['source']if max(keep['design'])>-100 else '')
        a=read(root/'cases'/(env.digest(tag)+'.json'))
        assert a['tag']==tag and a['stamp']==env.digest(v) and a['scores'].count(-100)==len(a['failed'])
        scores[tag]=a['scores'];val[tag]=v['selection']
    assert set(ledger)==touched and len(touched)==54
    x,w=[np.array([[z[q]for q in row]for row in refs])for z in (scores,val)]
    a,fams=met.evaluate(x,w)
    row=dict(seed=s,condition=m,**a,**{f+'_set':a[0]['set']for f,a in zip(met.F,fams)})
    return row,ps.tokens(touched,ledger),x
def report():
    sig=contract()
    assert read(ROOT/'lock.json')==sig
    old={(int(v['seed']),v['condition']):v for v in csv.DictReader((HERE/'tables/rules_seeds.csv').open())if v['method']=='opt'}
    records=[];pay=[];details=[]
    for s in c.SEEDS:
        refs,plan=design(s)
        a=[]
        for m in CONDITIONS:
            r,p,x=arm(s,m,refs,plan,sig)
            a.append(p)
            for i,slot in enumerate(x):
                for j,draw in enumerate(slot):
                    for k,f in enumerate(met.F):
                        details.append(dict(seed=s,condition=m,slot=i+1,draw=j+1,problem=f,
                                       **{f'test_{h+1:02d}':v for h,v in enumerate(draw[k*40:k*40+40])}))
            prev=float(old[s,m]['set'])
            records.append(dict(**r,old_set=prev,abs_change=abs(r['set']-prev)))
        pay.append(dict(seed=s,**{k:sum(p[k]for p in a)for k in a[0]}))
    assert len(records)==12 and sum(d['calls']for d in pay)==648 and len(details)==324
    choices={(d['seed'],d['condition']):d for d in records}
    sd=lambda m,ids:st.stdev(choices[s,m]['set']for s in ids)
    summary=list(scoring.subsets(records,('condition',)))
    for d in summary:
        d['sd']=sd(d['condition'],c.SEEDS)
        print(d['condition'],*[f"{k} {d[k]:.3f}"for k in ('set','sd','gain','abs_change','failed_programs')])
    output=[]
    for key in ('set','failed_programs','gain','held_gain','abs_change'):
        delta=[choices[s,'clarified'][key]-choices[s,'original'][key]for s in c.SEEDS]
        output.append(dict(metric=key,**met.paired(delta)))
    z=sd('clarified',c.SEEDS)-sd('original',c.SEEDS)
    omit=[sd('clarified',seeds)-sd('original',seeds)for drop in c.SEEDS for seeds in [[s for s in c.SEEDS if s!=drop]]]
    tail=[dict(diff=z,omit_min=min(omit),omit_max=max(omit))]
    print(tail)
    for k,values in dict(summary=summary,seeds=records,pairs=output,physical=pay,spread=tail,programs=details).items():
        scoring.out('paired_'+k,values)
if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1]=='seal':
        ROOT.mkdir(exist_ok=True)
        for m in CONDITIONS:(ROOT/m).mkdir(exist_ok=True)
        k=contract();lock(ROOT/'lock.json',k);print('Matched counterbalanced design verified',env.digest(k))
    elif sys.argv[1]=='report':report()
    elif sys.argv[1]=='worker':run(int(sys.argv[2]))
    else:
        os.nice(12)
        ids=list(map(int,sys.argv[1:]))
        assert ids and all(s in c.SEEDS for s in ids)and len(set(ids))==len(ids)
        def worker(s):
            with (ROOT/f'{s}.log').open('a',buffering=1)as f:
                p=subprocess.run([sys.executable,'-Bu',__file__,'worker',str(s)],stdout=f,stderr=subprocess.STDOUT)
            print(s,p.returncode,flush=True);return p.returncode
        with ThreadPoolExecutor(3) as workers:codes=list(workers.map(worker,ids))
        raise SystemExit(int(any(codes)))
