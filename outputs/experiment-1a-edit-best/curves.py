"""Read the two arms of Experiment 1A. Nothing in this script calls a model.

Run with no arguments for the completed comparison, or with --check for
the common prefix of all 90 pairs. Use --data for the full chart input.
"""
from pathlib import Path
import json, hashlib, statistics as st, sys, csv, collections

ROOT=Path(__file__).resolve().parent
def read(p):
    return json.loads(p.read_text())
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
plan=read(ROOT/'plan.json')
frozen=read(ROOT/'verified.json')
base=ROOT/plan['source']
assert digest(read(base/'inner-design.json'))==plan['original_plan_digest']
families=plan['families']
skills=plan['skills']
seeds=plan['seeds']
names=('edit-best','edit-latest')
def status(z):
    # These are independent checks of the parent choice and downstream scoring.
    ordered=[]
    for h,r in enumerate(z,1):
        assert len(r['design'])==28 and len(r['selection'])==12
        ordered.append((r['design'].count(-100),-st.mean(r['design']),h))
        top=min(ordered)[2]
        assert r['kept']==top
        assert z[top-1]['selection']==r['selection']
        yield top

def load():
    pairs={}
    for s in seeds:
        for a in skills:
            for f in families:
                tag=f'{s}/{a}/{f}'
                new=read(ROOT/'best'/(tag+'.json'))
                old=read(base/'pilot'/(tag+'.json'))
                assert digest(old)==frozen['tracks'][tag]['sha256'] and len(old)==20
                assert 2<=len(new)<=20
                assert all(all(new[i][k]==v for k,v in old[i].items()) for i in [0,1])
                for i,r in enumerate(new):
                    assert r['iteration']==i+1 and r['parent']==(new[i-1]['kept'] if i else None)
                    if r['shared']:
                        assert all(r[k]==old[i][k] for k in ('source','design','error'))
                pairs[(f,a,s)]=(new,old)
    n=min(len(a) for a,b in pairs.values())
    if '--check' not in sys.argv:
        assert n==20 and read(ROOT/'finished.json')['drafts']==1800
    D={}
    for f in families:
        D[f]={}
        for skill in skills:
            cells=[]
            for arm in range(2):
                group=[]
                for s in seeds:
                    rows=pairs[f,skill,s][arm][:n]
                    seq=[]
                    for i,j in enumerate(status(rows)):
                        r=rows[i]
                        parent=(r['parent'] or 0) if arm==0 else i
                        seq.append([st.fmean(r['design']),st.fmean(rows[j-1]['design']),
                                    st.fmean(r['selection']),r['design'].count(-100),
                                    j,parent,rows[j-1]['design'].count(-100),
                                    r['selection'].count(-100),int(r.get('shared',False))])
                    group.append(seq)
                cells.append(group)
            D[f][skill]=cells
    return D,n

def export(D):
    path=ROOT/'scores-by-generation.csv'
    with path.open('w',encoding='utf-8',newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(['problem','skill','seed','revision','H','current_28','retained_28',
                         'retained_12','current_failures','retained_H','parent_H','retained_failures_28',
                         'retained_failures_12','reused_original_request'])
        for f,aa in D.items():
            for a,arms in aa.items():
                for name,arm in zip(names,arms):
                    for s,z in zip(seeds,arm):
                        for i,row in enumerate(z,1):
                            writer.writerow([f,a,s,name,i,*row])
    assert sum(1 for _ in path.open())==3601

def statistics(D,n):
    out={}
    for f in [*families,'all']:
        fam=families if f=='all' else [f]
        groups=[D[g][a] for g in fam for a in skills]
        def values(h,k,arm):
            return [st.fmean(p[arm][s][h-1][k] for p in groups) for s in range(len(seeds))]
        item={}
        for event,k in (('current_28',0),('kept_28',1),('kept_12',2)):
            traces=[[values(h,k,arm) for h in range(1,n+1)] for arm in (0,1)]
            assert traces[0][:2]==traces[1][:2]
            gap=[a-b for a,b in zip(traces[0][-1],traces[1][-1])]
            item[event]={names[m]:[round(st.fmean(v),5) for v in traces[m]] for m in [0,1]}
            item[event].update(final_gap_by_seed=[round(v,5) for v in gap],
                               gap=round(st.fmean(gap),5),sd_pair=round(st.stdev(gap),5))
        for i,mode in enumerate(names):
            paths=[seq for p in groups for seq in p[i]]
            item[mode]={'failed_maps':sum(t[3] for seq in paths for t in seq),
                        'failed_drafts':sum(t[3]>0 for seq in paths for t in seq),
                        'complete_runs':sum(not any(t[3] for t in seq) for seq in paths),
                        'failed_12_last':sum(seq[-1][7] for seq in paths)}
        item['paired_complete']=sum(not any(t[3] for i in [0,1] for t in p[i][s]) for p in groups for s in range(5))
        out[f]=item
    return out

if __name__=='__main__':
    D,n=load()
    if '--data' in sys.argv:
        print(json.dumps({'seeds':seeds,'data':D},separators=(',',':')))
    else:
        info=statistics(D,n)
        if '--export' in sys.argv:
            assert n==20 and '--check' not in sys.argv
            export(D)
        print('All pairs through H'+str(n))
        for f,report in info.items():
            if '--check' in sys.argv:
                print(f,[(k,report[k]['edit-best'][-1],report[k]['edit-latest'][-1]) for k in ('current_28','kept_12')])
            else:
                print(f,json.dumps(report))
