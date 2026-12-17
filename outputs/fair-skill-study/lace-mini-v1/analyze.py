"""Offline numerical audit. No agents, API or evaluator needed. Python 3.10+."""
from pathlib import Path
from statistics import fmean as avg
import hashlib,itertools,json,sys,csv
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(OUT.parent/'mini-set-v1'))
from metrics import summarize,means,diff
OPS=('LR','RR','CC','SYN','DI')
def load(p):return json.loads((OUT/p).read_text())
def sha(p):return hashlib.sha256((OUT/p).read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def big(rows,idx):
    # Score one given set of training implementations at a time, across 2 searches.
    points=[[avg(r['scores'][i] for r in q) for q in rows] for i in idx]
    val=avg(map(max,points))
    fams=[points[i:i+len(idx)//3] for i in range(0,len(idx),len(idx)//3)]
    fixed=avg(max(map(avg,zip(*block))) for block in fams)
    return {'U':val,'within':val-fixed,'fixed':fixed,**{f:avg(map(max,b)) for f,b in zip(('tsp','cvrp','bp'),fams)},
            'invalid':sum(r['scores'][i]==-100 for q in rows for r in q for i in idx)}
def describe(vs):
    return dict(mean=means(vs),wins_ties_losses={k:[sum(v[k]>1e-9 for v in vs),sum(abs(v[k])<=1e-9 for v in vs),sum(v[k]<-1e-9 for v in vs)] for k in vs[0]},
           by_seed=vs)
def contrasts(by):
    keys=next(iter(by.values())).keys()
    out={}
    combos=[k for k in keys if k.startswith('mix_')]
    def gap(key,aa,bb):
        if not (aa and bb and all(k in keys for k in aa+bb)):return
        vs=[diff(means([row[k] for k in aa]),means([row[k] for k in bb])) for row in by.values()]
        out[key]=describe(vs)
    for op in OPS:
        k='swap_'+op
        for base in ('original','skip','native'):gap(k+'-'+base,[k],[base])
        gap('inc_'+op,[k for k in combos if op in k.split('_')],[k for k in combos if op not in k.split('_')])
        gap('leave_'+op,['full'],['drop_'+op])
        gap('cost_'+op,['full'],['replace_'+op])
        gap('force_'+op,['force_'+op],['parents'])
    gap('rank_mix',['rank_'+k[4:] for k in combos],combos)
    gap('balanced-original',combos,['original'])
    for base in ('full','original'):gap('rank_'+base,['rank_'+base],[base])
    for b in ('skip','initial','native','parents'):gap('original-'+b,['original'],[b])
    return out
def summary(p,rows,cases,fresh):
    by={}
    for s,q in p['teams'].items():
        scores={}
        arms=p['arms'] if fresh else [k for k in q['arms'] if k!='native']
        for k in arms:
            team=q['arms'][k]
            def tags(i):
                if fresh:return p['jobs'][s+'/'+digest(q['texts'][i])[:24]]
                return q['train'][i]
            parts=[[rows[t] for t in tags(i)] for i in team]
            rec=summarize(parts,cases) if fresh else big(parts,cases)
            assert abs(rec['U']-big(parts,cases)['U'])<1e-7
            assert rec['within']>=-1e-8
            scores[k]=rec
        by[s]=scores
    return dict(means={k:means([a[k] for a in by.values()]) for k in arms},by_seed=by,contrasts=contrasts(by))
def main():
    p=load('frozen.json');bank=load('scores.json')
    assert sha('frozen.json')==bank['lock'] and digest(load('panels.json'))==p['panel']
    assert all(sha(k)==v for k,v in p['files'].items())
    assert [z['id'] for z in load('panels.json')['cases']]==bank['order']
    out={}
    for label,idx in [('both',range(48)),('a',[i for i in range(48) if i%16<8]),('b',[i for i in range(48) if i%16>=8])]:
        for f in (True,False):
            scope=('fresh_' if f else 'frozen_')+label
            out[scope]=summary(p,bank['rows'],idx,f)
    stats={}
    for op in OPS:
        v={}
        for s,q in p['teams'].items():
            c=load('trials/'+s+'-'+op+'.json')
            z=q['arms'];t=q['texts'];rr=[bank['rows'][u] for u in q['train'][op]]
            raw=big([rr],range(48))
            orig=big([[bank['rows'][u] for u in q['train']['s18']]],range(48))
            old_scores=[avg(bank['rows'][u]['scores'][i] for u in q['train'][item]) for item in z['parents'] for i in range(48)]
            margin=[avg(r['scores'][i] for r in rr)-max(old_scores[i::48]) for i in range(48)]
            v[s]=dict(edited=c['changed'],novel=c['skill'] not in [t['s%02d'%i] for i in range(1,18)],
                survived=op in z['swap_'+op],full=op in z['full'],same_as_s18=c['skill']==t['s18'],
                invalid_train=sum(x==-100 for x in c['robust_d']+c['robust_s']),
                parent_stats=c['selection_note'],raw=raw,relative=raw['U']-orig['U'],new_wins=sum(x>1e-8 for x in margin),
                conditional_gain=avg(max(0,x) for x in margin))
        stats[op]=v
    out['proposals']=stats
    (OUT/'results.json').write_text(json.dumps(out,indent=1,allow_nan=False))
    with (OUT/'paired.csv').open('w',encoding='utf-8-sig',newline='') as fh:
        w=csv.writer(fh);cols=('U','tsp','cvrp','bp','within','absolute','redraw','invalid')
        w.writerow(['scope','seed','method','members',*cols])
        for scope,row in out.items():
            if scope=='proposals':continue
            for s,line in row['by_seed'].items():
                for k,d in line.items():w.writerow([scope,s,k,','.join(p['teams'][s]['arms'][k]),*[d.get(v) for v in cols]])
    for op in stats:print(op,'edits,novel,survived,full,paired candidate delta,additional UH',*[sum(x[k] for x in stats[op].values()) for k in ('edited','novel','survived','full')],*[round(avg(x[k] for x in stats[op].values()),4) for k in ('relative','conditional_gain')])
    for name in ('fresh_both','frozen_both'):
        print(name)
        for k,d in out[name]['means'].items():
            if k.startswith(('swap_','rank_full','rank_original')) or k in ['original','initial','native','skip','full','parents']:
                print(k,*[round(d.get(v,0),4) for v in ('U','within','absolute','redraw','tsp','cvrp','bp','invalid')])
        for k,d in out[name]['contrasts'].items():
            if k.startswith(('inc_','cost_','leave_','force_','rank_mix','balanced-original')) or k.endswith('-original'):
                print(k,round(d['mean']['U'],4),round(d['mean']['within'],4),d['wins_ties_losses']['U'])
if __name__=='__main__':main()
