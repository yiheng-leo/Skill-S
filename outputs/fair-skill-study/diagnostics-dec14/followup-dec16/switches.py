"""Descriptive within-type winner changes. Does not call an LLM or execute generated code."""
from collections import Counter, defaultdict
from itertools import groupby
from operator import itemgetter
import sys
import pattern as p
from format_check import canon
from pattern import np, met, scoring
def groups_for(seed,data):
    assert set(data)=={'start','same','set','informed','transfer','top','match','postopt'}
    blocks=defaultdict(list)
    panel=data['transfer'][2]
    for i,v in enumerate(panel):
        assert met.F[i//40]==v['family']
        blocks[v['family'],v['size'],v['group']].append(i)
    assert len(blocks)==12 and all(len(a)==10 for a in blocks.values())
    good={m:(x>-100).all((0,1))for m,(x,_,_)in data.items()}
    joint=good['transfer']&good['informed']
    results=[]; examples=[]
    for m,(x,docs,cases)in data.items():
        assert x.shape==(3,3,120) and panel==cases
        winners=np.zeros(120,dtype=int)
        for j,fam in enumerate(met.F):
            _,gaps,decided=p.diagnostic(x[:,:,40*j:40*j+40])
            assert (decided.sum(0)<=1).all()
            winners[40*j:40*j+40]=np.arange(1,4)@decided
        for (f,n,grp),ids in blocks.items():
            common=dict(seed=seed,method=m,problem=f,size=n,setting=grp)
            active=[int(winners[k])for k in ids if winners[k]]
            distinct={docs[i-1]for i in active}
            normalized={canon(text)for text in distinct}
            g=dict(**common,eligible=int(good[m][ids].sum()),unique=len(active),
                   slots=len(set(active)),texts=len(distinct),changed=int(len(set(active))>=2),
                   distinct_changed=int(len(distinct)>=2),format_changed=int(len(normalized)>=2),
                   winners=''.join(str(winners[k])if good[m][k]else 'x' for k in ids))
            if m in ('informed','transfer'):
                strict={int(winners[i])for i in ids if joint[i] and winners[i]}
                g.update(shared_eligible=int(joint[ids].sum()),shared_changed=int(len(strict)>=2))
                assert g['shared_changed']<=g['changed']
            else:g.update(shared_eligible='',shared_changed='')
            results.append(g)
            if not g['changed']:continue
            seen=set()
            for k in ids:
                a=int(winners[k])
                if not a or a in seen:continue
                seen.add(a); gap=float(min(x[a-1,:,k])-max(np.delete(x[:,:,k],a-1,0).flat))
                assert gap>met.EPS
                examples.append(dict(**common,case=k%40+1,instance=cases[k]['id'],slot=a,margin=gap,
                    **{f's{j+1}_r{r+1}':float(x[j,r,k])for j in range(3)for r in range(3)}))
    return results,examples
def collect():
    rows=[];examples=[]
    for seed,items in groupby(p.generate('confirm'),itemgetter(0)):
        z={m:(x,docs,cases)for _,b,m,x,docs,_,cases in items}
        a,e=groups_for(seed,z)
        rows+=a;examples+=e
    return rows,examples
def counts(rows):
    by=defaultdict(list)
    for r in rows:
        by[r['method']].append(r)
    stats=[];seeds=[]
    for m,items in by.items():
        for key in ['all','early','later',*met.F]+sorted({r['seed']for r in items}):
            sub=[r for r in items if key=='all' or key in (r['problem'],r['seed'],'early' if r['seed']<91704 else 'later')]
            if not sub:continue
            z=dict(method=m,part=key,groups=len(sub),eligible_groups=sum(r['eligible']>=2 for r in sub),
                   changed=sum(r['changed']for r in sub),distinct_changed=sum(r['distinct_changed']for r in sub),
                   format_changed=sum(r['format_changed']for r in sub),
                   cases=len(sub)*10,eligible=sum(r['eligible']for r in sub),decisive=sum(r['unique']for r in sub))
            if sub[0]['shared_eligible']!='':
                z.update(shared_eligible=sum(r['shared_eligible']for r in sub),
                         shared_enough=sum(r['shared_eligible']>=2 for r in sub),
                         shared_changed=sum(r['shared_changed']for r in sub))
            else:z.update(shared_eligible='',shared_enough='',shared_changed='')
            (seeds if isinstance(key,int)else stats).append(z)
    index={(r['method'],r['part']):r for r in seeds}
    ids=sorted({r['part']for r in seeds})
    pairs=[]
    for k in ['changed','distinct_changed','format_changed','shared_changed','eligible_groups','decisive']:
        diffs=[index['transfer',s][k]-index['informed',s][k] for s in ids]
        pairs.append(dict(metric=k,**met.paired(diffs)))
    return stats,seeds,pairs
def selfcheck():
    vals=np.zeros((3,3,120))
    vals[1,:,0]=[1,2,3];vals[0,:,4]=[2,3,1];vals[1,0,4]=1
    vals[1,0,5]=vals[1,1,5]=2
    vals[2,:,7]=4;vals[0,0,7]=-100
    panel=[dict(family=met.F[i//40],id='test'+str(i),size=i%2,group=str((i%4)//2))for i in range(120)]
    allm=['start','same','set','informed','transfer','top','match','postopt']
    def mine():
        v={a:(vals.copy(),list('xxx')if a=='start'else list('abc'),panel)for a in allm}
        v['informed'][0][0,1,0]=-100
        return groups_for(0,v)
    a,_=mine();assert sum(v['changed']for v in a)==0
    vals[1,0,4]=0
    a,e=mine()
    assert len(e)==14 and sum(v['changed']for v in a)==7
    assert sum(v['distinct_changed']for v in a)==6
    assert sum(v['shared_changed']==1 for v in a)==0
    z,_,_=counts(a)
    assert next(v for v in z if v['part']=='all' and v['method']=='transfer')['decisive']==2
if __name__=='__main__':
    selfcheck()
    rows,examples=collect()
    stats,seeds,pairs=counts(rows)
    if '--final'in sys.argv:
        assert {v['seed']for v in rows}==set(p.CONF)and len(rows)==6*8*12
        for k,tbl in dict(groups=rows,examples=examples,summary=stats,seeds=seeds,pairs=pairs).items():
            scoring.out('switch_'+k,tbl)
    for z in stats:
        if z['part']=='all':print(z['method'],*[z[k] for k in ('changed','groups','distinct_changed','shared_changed','eligible_groups','decisive')])
    print('Example',[(r['case'],r['slot'])for r in examples if r['method']=='transfer'][:3])

