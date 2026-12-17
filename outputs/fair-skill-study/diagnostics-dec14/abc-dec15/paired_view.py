"""A compact paired readout. No provider, generated programs or path changes."""
from pathlib import Path
from statistics import fmean,median
from collections import defaultdict
import csv,sys,time
D=Path(__file__).resolve().parent/'tables'
def data(name):
    with (D/(name+'.csv')).open()as f:return list(csv.DictReader(f))
keys=['set','fixed','gain','held_gain','blind']
def write(fn,rows):
    target=D/fn;t=target.with_suffix('.writing')
    with t.open('w',newline='')as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)
    t.replace(target)
def compact():
    score={(int(r['budget']),int(r['seed']),r['method']):r for r in data('scores')}
    cost={(int(r['budget']),int(r['seed']),r['method']):r for r in data('resources')}
    assert set(score)==set(cost)
    seeds=sorted({s for _,s,k in score})
    g=[];out=[]
    for b in [36,72,144]:
        a=[]
        for s in seeds:
            if (b,s,'set')not in score:continue
            u,v=[score[b,s,k] for k in ('set','opt')]
            S,O=[cost[b,s,k] for k in ('set','opt')]
            assert int(S['train_draws'])==b and int(O['train_draws'])<=b
            row=dict(budget=b,seed=s,cohort='new' if s>=91601 else 'prior')
            for k in keys:
                row['Skill-S '+k]=round(float(u[k]),6)
                row['SkillOpt '+k]=round(float(v[k]),6)
                row['diff '+k]=round(float(u[k])-float(v[k]),6)
            for lab,info in [('Skill-S ',S),('SkillOpt ',O)]:
                for m in ('train_draws','train_tokens','test_tokens'):row[lab+m]=int(info[m])
            row['diff set minus diff fixed']=round(row['diff set']-row['diff fixed'],6)
            assert abs(row['diff set minus diff fixed']-row['diff gain'])<2e-6
            row.pop('diff set minus diff fixed')
            a.append(row);out.append(row)
        if not a:continue
        for key in keys:
            delta=[q['diff '+key] for q in a]
            if len(a)>1:
                leave1=[fmean(delta[:i]+delta[i+1:])for i in range(len(a))]
            else:leave1=['']
            r=dict(budget=b,paired_seeds=len(a),metric=key,skill_s=round(fmean(q['Skill-S '+key]for q in a),5),
                   skillopt=round(fmean(q['SkillOpt '+key]for q in a),5),mean_difference=round(fmean(delta),5),
                   median_difference=round(median(delta),5),lowest_mean_without_one=min(leave1),highest_mean_without_one=max(leave1))
            g.append(r)
        print('Seed differences at',b,'(Set, Gain, third-draw Gain)',
              [(r['seed'],*[round(r['diff '+k],2)for k in ('set','gain','held_gain')]) for r in a])
    if '--final'in sys.argv:assert len(g)==15 and len(out)==18
    write('seed_pairs.csv',out)
    write('omit_one.csv',g)
def changes():
    """Paired changes for the same training seeds, without selecting a favorable peak."""
    import metrics_abc as m
    p=data('paths')
    end=data('scores')
    out=[]
    ids=(91501,91502,91503,91601,91602,91603)
    final='--final' in sys.argv
    for k in ['set','opt','wide','random']:
        for stage in ['selection','progress','confirm']:
            if stage=='confirm':
                rows=[r for r in end if r['method']==k]
                checkpoints=[(36,72),(72,144),(36,144)]
                prefix=''
            else:
                rows=[r for r in p if r['method']==k and
                      (k!='opt' or r['horizon']=='144') and r[stage+'_set']!='']
                checkpoints=[(6,36),(36,72),(72,144),(108,144),(6,144)]
                prefix=stage+'_'
            vals={(int(r['seed']),int(r['budget'])):r for r in rows}
            assert len(vals)==len(rows)
            for lo,hi in checkpoints:
                if not all((s,b)in vals for s in ids for b in (lo,hi)):
                    if final:raise ValueError((k,stage,lo,hi))
                    continue
                level={}
                for key in ('set','fixed','gain'):
                    u,v=[[float(vals[s,b][prefix+key])for s in ids]for b in (lo,hi)]
                    delta=[y-x for x,y in zip(u,v)]
                    level[key]=delta
                    r=m.paired(delta)
                    stay=[fmean(delta[:i]+delta[i+1:])for i in range(len(ids))]
                    out.append(dict(method=k,panel=stage,lower=lo,upper=hi,metric=key,
                        start=fmean(u),end=fmean(v),change=r['mean'],up=r['wins'],flat=r['ties'],down=r['losses'],
                        sd=r['sd'],interval_lo=r['lo'],interval_hi=r['hi'],
                        omit_one_lo=min(stay),omit_one_hi=max(stay),
                        **{'change_'+str(s):d for s,d in zip(ids,delta)}))
                assert all(abs(y-z-x)<5e-8 for x,y,z in zip(level['gain'],level['set'],level['fixed']))
    if final:assert len(out)==156
    if out:write('growth.csv',out)
if __name__=='__main__':
    compact()
    changes()

