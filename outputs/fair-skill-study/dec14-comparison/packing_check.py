"""Cheap bin packing feasibility and legal online-strategy probes. No model calls."""
from common import *
from verify_matched import reference
from collections import Counter
def play(row,rule):
    room=[]
    for item in row['items']:
        valid=[j for j,r in enumerate(room) if r>=item]+[len(room)]
        bins=tuple(room[j]for j in valid[:-1])+(row['capacity'],)
        j=valid[choose(item,bins,rule)]
        if j==len(room):room.append(row['capacity'])
        room[j]-=item
        assert room[j]>=0
    assert len(room)*row['capacity']-sum(room)==sum(row['items'])
    return len(room)

def choose(item,bins,rule):
    kind,t,w=rule
    if kind=='first':return 0
    if kind=='worst':
        return max(range(max(1,len(bins)-1)),key=bins.__getitem__)
    def value(b):
        room=(b-item)*100/bins[-1]
        if kind=='exact':return -room+w*(room==0)
        if kind=='small':return -room-w*(0<room<t)
        if kind=='reserve':return -room+w*(room>=t)
        if kind=='middle':return -room-w*(t<=room<50)
        return -room
    return max(range(len(bins)),key=lambda j:value(bins[j]))

def evaluate():
    train=[[x for x in env.CASES[s]if x['family']=='bp']for s in ['design','selection']]
    rules=[('best',0,0),('first',0,0),('worst',0,0),('exact',0,100)]
    for kind,ts in [('small',[5,10,15,20]),('reserve',[50,60,70]),('middle',[20,30,40])]:
        rules.extend((kind,n,z)for n in ts for z in [10,25,50,75])
    def score(ds,k):
        return [100*(reference(c)/play(c,rules[k])-1)for c in ds]
    design=[score(train[0],i)for i in range(len(rules))]
    shortlist=sorted(range(len(rules)),key=lambda k:-fmean(design[k]))[:3]
    chosen=max([0]+shortlist,key=lambda k:fmean(score(train[1],k)))
    team=[0]
    for _ in range(2):
        k=max((i for i in range(len(rules)) if i not in team),key=lambda i:
          (fmean(map(max,zip(*(design[j]for j in team+[i])))),fmean(design[i])))
        team.append(k)
    lock(HERE/'packing_choice.json',dict(rules=rules,single=chosen,coverage=team,shortlist=shortlist))
    ds=read(BASE/'instances.json')['cases'][80:]
    assert len(ds)==40 and all(c['family']=='bp' and play(c,rules[0])==reference(c) for c in ds)
    stats={}
    for key,cases in [('design',train[0]),('selection',train[1]),('test',ds)]:
        refs=list(map(reference,cases))
        lb=[(sum(c['items'])+c['capacity']-1)//c['capacity']for c in cases]
        bfd=[reference(dict(c,items=sorted(c['items'],reverse=True)))for c in cases]
        pv=[score(cases,i)for i in team]
        u=list(map(max,zip(*pv)));individual=score(cases,chosen)
        stats[key]=dict(n=len(cases),volume_optimal=sum(x==y for x,y in zip(refs,lb)),
          offline_example=sum(y<x for x,y in zip(refs,bfd)),deployed=fmean(individual),
          wtl=[sum(x>0 for x in individual),sum(x==0 for x in individual),sum(x<0 for x in individual)],
          hindsight=fmean(u),lift_cases=sum(x>0 for x in u),
          team_performance=[dict(rule=rules[j],mean=fmean(v),wins=sum(x>0 for x in v),losses=sum(x<0 for x in v))for j,v in zip(team,pv)])
    return dict(rules=len(rules),chosen=rules[chosen],team=[rules[j]for j in team],stats=stats)
if __name__=='__main__':
    r=evaluate();write(HERE/'packing_check.json',r)
    print(r['team'],r['chosen'])
    for k,v in r['stats'].items():print(k,v)

