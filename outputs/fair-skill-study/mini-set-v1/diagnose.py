"""Small archived and CS checks. Reads locked inputs and verifies pairing and program identity."""
from choose import *
def diagnose():
    plan=read(OUT/'locked.json')
    assert sha(OUT/'training-plan.json')==plan['training']
    records={}
    for s in SEEDS:
        old,m=start(s);g=read(OUT/f'proposal-{s}.json')
        team=plan['teams'][str(s)]
        assert team==pack(s,True)
        def req(what,tag):
            return read(ROOT/'calls'/what/str(s)/'s18'/(tag+'.json'))['request']
        for tag in ['propose']+[f'{r}/inner/{f}/{k}' for r in ('a','b') for f in FAMILIES for k in (1,2)]:
            a,b=req('fair-confirm-skill',tag),req(NAME,tag)
            assert {k:a[k] for k in a if k!='messages'}=={k:b[k] for k in b if k!='messages'}
            if tag=='propose':
                assert b['messages'][1]['content']==a['messages'][1]['content']+APPEND
                p=a['messages'][1]['content']
        skillid=p.split('Designated parent ')[-1].split(' ')[0]
        parent=next(v for v in old if v['id']==skillid)
        f=next(k for k in FAMILIES if 'Focus interface:\n'+env.evaluation.TASKS[k] in p)
        def compare(item):
            full=prior.data([item])[0,:,:84]
            base=prior.data([parent])[0,:,:84]
            gaps=(full-base).mean(axis=0).reshape(28,3)
            focus=FAMILIES.index(f)
            whole=prior.choose(old+m[-3:-1]+[item])
            zero=prior.choose(old+m[-3:-1])
            return dict(new_doc=item['skill'] not in [t['skill'] for t in m[:-1]],same_parent=item['skill']==parent['skill'],
             invalid_draw_cases=int((full==-100).sum()),target_design_change=float(gaps[:,focus].mean()),
             rest_design_change=float(np.delete(gaps,focus,axis=1).mean()),changed_cases={k:int((abs(gaps[:,j])>1e-9).sum()) for j,k in enumerate(FAMILIES)},
             retained=item['id'] in [t['id'] for t in whole],full_training_change=prior.merit(whole)-prior.merit(zero))
        records[str(s)]=dict(focus=f,parent=skillid,original=compare(m[-1]),edited=compare(g))
    lock_json(OUT/'operator-audit.json',records)
    for s,d in records.items():
        print(s,d['focus'],d['parent'],*[tuple(d[arm][k] for k in ('new_doc','same_parent','retained')) for arm in ('original','edited')])
    if not (OUT/'scores.json').exists():return
    saved=read(OUT/'scores.json');old_scores={}
    for sub in (R,ROOT/'resilience-study'/'confirm'):
        for b in (701,801):
            for arm,group in read(sub/f'cohort-{b}/scores.json')['results'].items():
                for rows in group.values():
                    for t in rows:
                        old_scores[t['tag']]={f:digest(code) for f,code in t['sources'].items()}
    for tag,kind in plan['readouts'].items():
        if kind=='cached':
            assert old_scores[TEMP+'/'+tag]==saved['rows'][tag]['code']
    res=read(OUT/'results.json')
    for name,summary in res['both']['means'].items():
        for s in SEEDS:
            labels=plan['teams'][str(s)]['text'][name]
            bundles=[[saved['rows'][f'{s}/{j}/{r}/{digest(t)[:24]}']['scores'] for r in (1,2,3)] for j,t in enumerate(labels)]
            a=np.asarray(bundles).mean(1)
            assert a.shape==(3,48)
            full=float(a.max(0).mean())
            per=float(a.reshape(3,3,16).mean(2).max(0).mean())
            metrics=res['both']['by_seed'][str(s)][name]
            assert abs(full-metrics['U'])<1e-8 and abs(full-per-metrics['within'])<1e-8
            assert abs(full-fmean(res[z]['by_seed'][str(s)][name]['U'] for z in ('part_a','part_b')))<1e-8
    print('Verified historical source hashes, main score and within-family gains for',len(res['both']['means'])*6,'set/seed combinations')
if __name__=='__main__':diagnose()
