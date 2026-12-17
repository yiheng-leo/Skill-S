"""Descriptive check of proposed skills versus previous survivors, on 36 selection cases only."""
from collections import Counter,defaultdict
from common import *

def report():
    stats=defaultdict(Counter);rows=[]
    for s in SEEDS:
        run=read(BASE/f'history/{s}/joint/g5.json')
        members={x['id']:x for x in run['members']}
        data={mid:[read(ROOT/'records'/(t+'.json'))['selection']for t in m['tags']]for mid,m in members.items()}
        assert all(len(v)==2 and len(v[0])==len(v[1])==36 for v in data.values())
        for i,m in enumerate(run['members'][3:],3):
            g=i//3;mid=m['id'];op=m['operator']
            before=run['rounds'][g-1]['ids']
            a,b=data[mid]
            avg=[(x+y)/2 for x,y in zip(a,b)]
            assert max(abs(x-y)for x,y in zip(avg,m['selection']))<1e-7
            old=[members[k]['selection']for k in before]
            guard=list(map(max,zip(*(draw for k in before for draw in data[k]))))
            floor=list(map(min,zip(a,b)))
            alt=list(map(max,zip(*old)))
            eq=any(all(abs(x-y)<=1e-8 for x,y in zip(avg,prev))for prev in old)
            beats=[x>y+1e-8 for x,y in zip(floor,guard)]
            wins=[x>y+1e-8 for x,y in zip(avg,alt)]
            assert all(not lo or hi for lo,hi in zip(beats,wins))
            z=dict(count=1,accepted=int(mid in run['rounds'][g]['ids']),final=int(mid in run['rounds'][-1]['ids']),
                repeated_text=int(m['skill']in [q['skill'] for q in run['members'][:i]]),same_profile=int(eq),
                invalid=int(min(a+b)<= -100),beat_avg=int(any(wins)),beat_both=int(any(beats)),n_avg=sum(wins),n_both=sum(beats))
            for k,fam in enumerate(env.FAMILIES):z[fam]=int(any(beats[k::3]))
            rows.append(dict(seed=s,member=mid,op=op,**z));stats[op].update(z)
    return dict(rows=rows,stats={op:dict(r)for op,r in stats.items()})
if __name__=='__main__':
    out=report();write(HERE/'operator_check.json',out)
    for op,k in out['stats'].items():print(op,k)

