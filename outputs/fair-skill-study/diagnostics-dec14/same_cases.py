"""Cross the archived and new sets of frozen programs. No learning and no model access."""
from inner import env,read,D,ROOT,lock,health,save,fcntl
from assess import score_draw,make_panel
from outer_summary import metrics,SEEDS
from statistics import fmean as avg
q=D/'outer'
old=ROOT/'lace-rounds-v1'
programs=read(old/'test-programs.json')
archive=read(old/'scores.json')['rows']
teams=read(old/'frozen.json')['teams']
summaries=read(old/'results.json')['means']
panels={str(s):make_panel(env.benchmarks,panel_key=f'skill-s-20261214-diagnostic-v1-{s}')for s in SEEDS}
assert {s:env.digest(v)for s,v in panels.items()}==read(q/'manifest.json')['panels']
panels['old']=read(old/'instances.json')['cases']
assert all(len(panel)==120 and [c['family'] for c in panel]==[f for f in env.FAMILIES for _ in range(40)]for panel in panels.values())
groups={'initial':'simple-unchanged','joint':'simple-36-3-set','native':'simple-36-3-opt'}
target=D/'same-cases.json'
def compute():
    health()
    lock(D/'same-case-plan.json',dict(groups=groups,panels={k:env.digest(p)for k,p in panels.items()},
        note='Post-hoc analysis to explain the change in scores. Keep the historical six trained runs and the current three as-is. Re-evaluate all frozen programs on each other’s cases with the same scoring and failure cost. No regeneration or training. Report new and old models on identical panels, avoiding any assumption that the starter is the only cause. No tuning on old cases.'))
    z=read(target) if target.exists()else {}
    for run in ('new','old'):
        for name,g in groups.items():
            rows={}
            if run=='new':
                for s in SEEDS:
                    xs=read(q/f'scores/{s}-{g}.json')['rows']
                    rows[str(s)]=[(read(D/(r['tag']+'.json'))['sources'],r['scores'])for r in xs]
            else:
                for s,t in teams.items():
                    rows[s]=[(programs[tag]['sources'],archive[tag]['scores'])for arr in t['tags'][name] for tag in arr]
            key=f'{run}-{name}'
            group=z.setdefault(key,dict(scores={}))
            for s,slots in rows.items():
                if s in group['scores']:continue
                assert len(slots)==9
                checks={}
                for p,items in panels.items():
                    vec=[]
                    for src,original in slots:
                        if (p==s and run=='new') or (run=='old' and p=='old'):values=original
                        else:
                            health()
                            values,_=score_draw(src,items,env,output=q)
                        vec.append(values)
                    u=metrics([vec[j:j+3]for j in [0,3,6]])
                    checks[p]=dict(score=u['set'],gain=u['gain'],failed=u['failed_programs'],**{f:v['set']for f,v in u['by_problem'].items()})
                group['scores'][s]=checks
                save(target,z)
            for stat in ['score','gain','tsp','cvrp','bp','failed']:
                labs=group['scores']
                v=dict(original=avg(r[s if run=='new'else 'old'][stat]for s,r in labs.items()),
                      same_old=avg(r['old'][stat]for r in labs.values()),
                      same_new=avg(r[str(p)][stat]for r in labs.values()for p in SEEDS))
                group[stat]=v
            assert run!='old' or abs(group['score']['original']-summaries[name]['U'])<1e-7
            save(target,z)
            print(key,group['score'],flush=True)
if __name__=='__main__':
    with (D/'samecase.lock').open('a')as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);compute()

