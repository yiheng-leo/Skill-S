"""Assemble compact report data exclusively from completed, auditable cells."""
from readout20 import *
from pathlib import Path
import io,zipfile
from collections import Counter,defaultdict
from statistics import mean,stdev
OUT=ROOT.parents[3]/'output'
DATA=ROOT/'analysis'
def table(rows):
    assert rows
    fp=io.StringIO()
    w=csv.DictWriter(fp,fieldnames=list(rows[0].keys()),lineterminator='\n')
    w.writeheader();w.writerows(rows)
    return fp.getvalue()
def training(s,m,q,vectors=None):
    from itertools import product
    d=rows(s,m,q);budget=cost_series(s,m,q,d)
    docs=d['teams']
    out=[]
    initial=[s.get(s.tag(j,START[s.start]))['selection']for j in range(3)]
    initial_mean=fmean(fmean(sl)for sl in initial)
    initial_pick=fmean(max(v)for v in zip(*initial,strict=True))
    def record(method,n,slot,j,scores_):
        if vectors is None:return
        names=[f'{t}{k:02d}'for k in range(1,13)for t in F]
        vectors.append(dict(seed=s.seed,start=s.start,method=method,opportunities=n,slot=slot,
                        draw=j,**dict(zip(names,map(float,scores_),strict=True))))
    if m=='set':
        for j,z0 in enumerate(initial,1):record('S0',3,1,j,z0)
    for i,team in enumerate(docs):
        arr=set20.cube(s,team)
        assert arr.shape==(3,3 if m=='set' else 1,80)
        for slot,line in enumerate(arr,1):
            for j,saved in enumerate(line,1):record(m,(i+1)*9,slot,j,saved[56:])
        avg=arr.mean(1)
        def scores(a):
            per=a.max(0).mean()
            fixed=fmean(a[:,k::2].mean(1).max()for k in range(2))
            return float(per),float(fixed),float(per-fixed)
        a,b,c=scores(avg[:,:56]);x,y,z=scores(avg[:,56:])
        one=[float(arr[np.arange(3),r,56:].max(0).mean())for r in product(range(arr.shape[1]),repeat=3)]
        assert len(one)==(27 if m=='set'else 1)and fmean(one)>=x-1e-9
        out.append(dict(**budget[i],design=a,design_fixed=b,design_gain=c,selection=x,selection_fixed=y,selection_gain=z,
               shared_start=initial_mean,shared_best_of_three=initial_pick,
               mean_characters=fmean(len(v['skill'])for v in team),mean_words=fmean(len(v['skill'].split())for v in team),
               one_program_mean=fmean(one),one_program_min=min(one),one_program_max=max(one),
               distinct=len(set(o['skill']for o in team)),failed_case_results=int((arr==-100).sum())))
    return out
def depths(s,m):
    # One row per family and draft number. Never use these numbers in the budget controller.
    tags=list(dict.fromkeys(t for t in rows(s,m,21)['tags']if t and t.startswith('impl/')))
    d=[]
    for n,tag in enumerate(tags):
        rec=s.get(tag)
        for k,f in enumerate(F):
            ts=rec['trials'][f]
            w=[]
            for t in ts:
                if not w or c.inner.key(t)>c.inner.key(w[-1]):w.append(t)
                else:w.append(w[-1])
            for j,(item,best)in enumerate(zip(ts,w)):
                d.append(dict(slot=int(tag.split('/')[2]),family=f,draft=j+1,raw=fmean(item['design']),
                    raw_invalid=item['design'].count(-100.),best=fmean(best['design']),
                    best_invalid=best['design'].count(-100.),picked=best['iteration'],final=rec['selected'][f],
                    error=item['error'][:40]))
    grouped=[]
    for f in F:
        for j in range(1,21):
            v=[r for r in d if r['family']==f and r['draft']==j]
            valid=[r['raw'] for r in v if r['raw_invalid']==0]
            assert len(v)==len(tags)
            grouped.append(dict(seed=s.seed,start=s.start,method=m,family=f,draft=j,n=len(v),
              mean_raw=fmean(a['raw']for a in v),mean_selected=fmean(a['best']for a in v),
              n_valid=len(valid),mean_valid_raw=fmean(valid)if valid else None,
              chosen_by_end=sum(a['final']==j for a in v),bad_cases=sum(a['raw_invalid']for a in v),
              timeouts=sum('Timeout' in a['error']for a in v)))
    return grouped
def export_cell(s,bag):
    stamp=read(s.p/'audit.json');assert stamp['passed']
    frozen=read(s.p/'freeze.json')
    results=read(s.p/'results.json')
    obs=read(s.p/'readout.json')
    assert digest(obs)==stamp['readout_hash']
    ix=SEEDS.index(s.seed)+1
    common=dict(seed=s.seed,order=ix,start=s.start)
    for r in stamp['physical']:bag['receipts'].append(dict(**common,**r))
    for method in METHODS:
        top=max(p[method]for p in frozen['plans'].values())
        hist=training(s,method,top,bag['training_vectors'])
        bag['training']+=hist
        bag['depths']+=depths(s,method)
        for v in range(3):
            name=s.tag(v,START[s.start])
            r=s.get(name)
            if method=='opt':continue
            for k,f in enumerate(F):
                t=r['trials'][f]
                bag['starters'].append(dict(**common,search=v+1,family=f,chosen=r['selected'][f],h1=fmean(t[0]['design']),h2=fmean(t[1]['design']),
                   h20=fmean(t[19]['design']),best=fmean(r['design'][k::2]),selection=fmean(r['selection'][k::2])))
    final_ids=read(s.p/'set'/'g020.json')['ids']
    for g in range(21):
        doc=read(s.p/'set'/f'g{g:03d}.json')
        for m in doc['added']:
            receipt=s.db.one("select finish from api where path=?",(m['proposal'],)) if m['slot']else None
            assert m['slot']==0 or receipt is not None
            bag['origins'].append(dict(**common,generation=g,skill=m['id'],operator=m['operator'],donor=m.get('donor',''),
                 donor_in_set=m.get('donor_in_set',''),parents=' '.join(m.get('parents',[])),survived=m['id']in doc['ids'],
                 length=len(m['skill']),reused=bool(m.get('fallback')),final=m['id']in final_ids,finish=receipt[0]if receipt else 'starter'))
    for scope,config in frozen['plans'].items():
        for m in METHODS:
            name=m+'-'+str(config[m])
            a,w=view(s,name)
            cp=checkpoint(s,m,config[m])
            label=dict(**common,comparison=scope,method=m,blocks=config[m])
            cost=cp['cost'];te=results['test_cost'][name]
            rec={k:v for k,v in cost.items()if k not in label}
            bag['budgets'].append(dict(**label,**rec,**te))
            for penalty in [-100,0]:
                truth=measures(a,w,penalty)
                assert truth==results['scores'][name][str(penalty)]
                for family,v in truth.items():bag['scores'].append(dict(**label,penalty=penalty,family=family,**v))
            for k,f in enumerate(F):
                vals=a[:,:,k]
                av=vals.mean(1)
                for l in range(3):
                    for i,item in enumerate(CASES['selection'][f]):
                        bag['selection'].append(dict(**label,family=f,instance=item['id'],slot=l+1,
                            v1=float(w[l,0,k,i]),v2=float(w[l,1,k,i]),v3=float(w[l,2,k,i])))
                fixedslot=int(np.argmax(av.mean(1)))
                for j in range(40):
                    top=av[:,j].max()
                    wins=np.flatnonzero(av[:,j]>=top-1e-9)
                    item=CASES['test'][f][j]
                    other=int(np.argsort(-av[:,j],kind='stable')[1])
                    for l in range(3):
                        bag['instances'].append(dict(**label,family=f,instance=item['id'],group=item['group'],size=len(item['coordinates'])-int(f=='cvrp'),capacity=item.get('capacity',''),
                           slot=l+1,skill_hash=digest(frozen['docs'][name][l])[:12],v1=float(vals[l,0,j]),v2=float(vals[l,1,j]),
                           v3=float(vals[l,2,j]),mean=float(av[l,j]),top=float(top),fixed=float(av[fixedslot,j]),is_fixed=int(l==fixedslot),
                           is_unique=int(len(wins)==1 and l in wins),is_tied=int(len(wins)>1 and l in wins),
                           strict=int(np.all(vals[l,:,j]>np.delete(vals[:,:,j],l,0).max(0)+1e-9)),
                           gain=float(top-av[fixedslot,j]),margin=float(top-av[other,j])))
            for j,doc in enumerate(frozen['docs'][name]):
                key=f"{s.start}/{s.seed}/{name}/{j+1}.md"
                bag['texts'][key]=doc
def summarize(bag):
    def select(rows,**filters):
        return [z for z in rows if all(z[k]==v for k,v in filters.items())]
    for a in STARTS:
        for scope in ('equal','tokens'):
            seeds=SEEDS if scope=='equal'else SEEDS[1:]
            for f in ('all',*F):
                for penalty in [-100,0]:
                    rows_=select(bag['scores'],start=a,comparison=scope,family=f,penalty=penalty)
                    for metric in ('set','fixed','gain','held_set','held_gain','blind','strict','failures'):
                        A,B=([select(rows_,method=m,seed=k)[0][metric]for k in seeds]for m in METHODS)
                        z=[x-y for x,y in zip(A,B)]
                        bag['contrasts'].append(dict(start=a,comparison=scope,family=f,penalty=penalty,metric=metric,n=len(z),
                            skill_s=fmean(A),skillopt=fmean(B),difference=fmean(z),sd=stdev(z),wins=sum(x>1e-9 for x in z),
                            losses=sum(x< -1e-9 for x in z),ties=sum(abs(x)<=1e-9 for x in z),
                            minimum=min(z),maximum=max(z)))
def main():
    check()
    bag={k:[]for k in ('scores','contrasts','instances','selection','budgets','depths','training','training_vectors','receipts','origins','starters')}
    bag['texts']={}
    for seed in SEEDS:
        for a in STARTS:export_cell(Study(seed,a),bag)
    summarize(bag)
    from specialists import records as participants
    bag["specialists"]=list(participants())
    assert len(bag["specialists"])==144
    assert len(bag['scores'])==120 and len(bag['instances'])==4800 and len(bag['budgets'])==20 and len(bag['selection'])==1440
    DATA.mkdir(exist_ok=True)
    for k,v in bag.items():
        if k!='texts':(DATA/(k+'.csv')).write_text(table(v))
    OUT.mkdir(exist_ok=True)
    w=OUT/'Skill-S-routing-H20.zip'
    with zipfile.ZipFile(w.with_suffix('.tmp'),'w',compression=zipfile.ZIP_DEFLATED,compresslevel=8)as bundle:
        for file in sorted(DATA.glob('*.csv')):bundle.write(file,file.name)
        for k,v in bag['texts'].items():bundle.writestr('final-skills/'+k,v)
        for name,doc in START.items():bundle.writestr('starters/'+name+'.md',doc)
        for p in ['protocol.md','run-notes.md','design.json','training.json','panels.json','seed1-budget.json','verify_tables.py','README.md','startup-before-import-fix.json','capacity-start.json','capacity-resume.json']:
            bundle.write(ROOT/p,p)
        for starter in STARTS:
            loc=ROOT/'preview36'/starter
            for name in ('verified-cost.json','results.json','readout.json','freeze.json'):
                bundle.write(loc/name,'early36/'+starter+'/'+name)
        bundle.write(ROOT/'preview36'/'scope.json','early36/scope.json')
        bundle.write(ROOT/'h20-operations.json','h20-operations.json')
        bundle.write(ROOT/'preview36'/'test-panel.json','early36/test-panel.json')
        for seed in SEEDS[1:]:
            for a in STARTS:bundle.write(home(seed,a)/'match.json',f'budget/{seed}/{a}.json')
    w.with_suffix('.tmp').replace(w)
    print(w.name,w.stat().st_size)
if __name__=='__main__':main()

