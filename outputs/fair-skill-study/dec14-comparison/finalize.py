"""Completely offline analysis. Run after experiment.py run. Option --progress audits a partial run."""
from common import *
import itertools,member_check
import verify_matched, ledger, summarize, identity_check, program_score, program_route, route_training, budget_check
from collections import Counter

def summary_paths(seeds):
    trows=[]
    erows=[]
    for s in seeds:
        for j in range(3):
            ep=HERE/'train'/'evo'/str(s)/str(j)
            tp=HERE/'train'/'trace'/str(s)/str(j)
            tr=read(tp/'trace-history.json')
            e=read(ep/'final.json')
            start=read(ROOT/'records'/f'fair-confirm-common/{s}/initial/{j}.json')['skill']
            assert len(tr['traces'])==27 and len(tr['proposals'])==3
            assert tr['winner'] in range(4)
            assert (start if tr['winner']==0 else tr['proposals'][tr['winner']-1]['skill'])==bundle('trace',s)[j]
            assert tr['accepted']==sum(z['status']=='included'for z in tr['traces'])
            assert tr['selected_score']==max([tr['starter_score']]+[z['score']for z in tr['proposals'] if z['eligible']])
            trows.append(dict(seed=s,chain=j,status=tr['status'],patches=tr['accepted'],eligible=sum(x['eligible']for x in tr['proposals']),
                errors=sum(z['role']=='error'for z in tr['traces']),changed=int(tr['winner']>0),start=tr['starter_score'],final=tr['selected_score']))
            ev=read(ep/'evo11.json')
            selected=max(z['selection'] for z in e['log'] if 'selection'in z)
            assert abs(ev['frontier'][0][1]-selected)<1e-8
            assert any('sha'in z and z['sha']==digest(e['text'])and abs(z['selection']-selected)<1e-8 for z in e['log'])
            erows.append(dict(seed=s,chain=j,changed=int(start!=e['text']),used=sum('selection'in z for z in e['log']),
                              start=e['log'][0]['selection'],final=selected))
    return {a:dict(rows=rows,stats={k:sum(row[k]for row in rows)for k in keys},
                    improved=sum(x['final']>x['start']+1e-9 for x in rows))
              for a,rows,keys in [('trace',trows,['patches','eligible','errors','changed']),('evo',erows,['changed','used'])]}

def main(full):
    audit=verify_matched.verify(full)
    print('Audit',audit['status'],audit['seeds_complete'],audit['different_scores'],'score discrepancies',flush=True)
    if audit['different_scores']:print('Mismatches',audit['examples'][:2],flush=True)
    for a,s in itertools.product(ARMS,SEEDS):
        if a not in ARMS[:2]and not(HERE/'trained'/a/f'{s}.json').is_file():continue
        route_training.train_choose(a,s)
        if all((ROOT/'records'/(t+'.json')).exists() for g in mapping(a,s) for t in g):
            program_route.program_routes(a,s)
    seeds=summarize.done()
    if not seeds:return
    assert seeds==audit['seeds_complete']
    paths=summary_paths(seeds)
    print('Trace',paths['trace']['stats'],'Evo',paths['evo']['stats'])
    s=summarize.analyze(ARMS,seeds)
    r=summarize.routing_report(ARMS,seeds)
    p=program_score.aggregate(ARMS,seeds)
    b=budget_check.panel(ARMS,seeds)
    for a in ARMS:
        m=s['means'][a]
        assert abs(m['routed']-r[a]['averages']['text']['routed'])<1e-7
        assert abs(m['U']-m['fixed']-m['within'])<1e-8
        assert p[a]['averages']['choices']['family']<=m['fixed']+1e-8
        print(a,'set, gain, blind, validation, 3 mixed routes:',*[round(i,4)for i in (m['U'],m['within'],m['routed'],r[a]['averages']['family']['routed'],b[a]['means']['offline']['three_mix'])])
    if not full:return
    assert seeds==list(SEEDS)
    idr=identity_check.evaluate(require_all=True)
    for a in ARMS:assert abs(idr['methods'][a]['total']['gain']-s['means'][a]['within'])<1e-8
    assert audit['different_scores']==0, 'Review score discrepancies before release'
    ledger.full()
    for name,report in dict(audit=audit,results=s,routing=r,program_scores=p,budget_check=b,identity=idr,training_choices=paths,member_check=member_check.measure(ARMS,seeds)).items():
        write(HERE/(name+'.json'),report)
    print('All offline result files ready')
if __name__=='__main__':main('--progress' not in sys.argv)

