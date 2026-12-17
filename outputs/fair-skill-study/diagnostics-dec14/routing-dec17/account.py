"""Logical training budget, physical receipts, and score-blind decisions to extend."""
from inner20 import *
from collections import Counter,defaultdict
import csv,math
from native20 import pos
import set20
METHODS=('set','opt')
def rows(s,kind,q):
    assert q>=1 and kind in METHODS
    if kind=='set':
        rounds=[read(s.p/'set'/f'g{i:03d}.json')for i in range(q)]
        tags=[tag for r in rounds for m in r['added']for tag in m['tags']]
        members=[m for r in rounds for m in r['added']]
        assert all([m['slot']==k and len(m['tags'])==3 and m['operator']==set20.schedule(k)for k,m in enumerate(members)])
        teams=[[members[int(mid[1:])-1]for mid in r['ids']]for r in rounds]
        docs=[m['skill']for m in teams[-1]]
        return dict(tags=tags,docs=docs,teams=teams)
    # Never infer the accepted documents from candidate quality. Read the actual trainer output.
    histories=[read(s.p/'opt'/str(j)/f'e{q:03d}.json')for j in range(3)]
    assert all(len(h['history'])==3*q for h in histories)
    tags=[];teams=[]
    for i in range(3*q):
        for j,h in enumerate(histories):
            row=h['history'][i]
            assert pos(row['stage'],j)==i*3+j
            tags.append(row['proposed_tag'])
        if i%3==2:
            teams.append([dict(skill=h['history'][i]['skill'],tags=[h['history'][i]['tag']]) for h in histories])
    docs=[h['skill']for h in histories]
    assert docs==[m['skill']for m in teams[-1]]
    return dict(tags=tags,docs=docs,teams=teams)
def records(s):
    # Index the provider receipts, assigning a tag to each *unique* implemented skill.
    imp=defaultdict(Counter);ops={m:defaultdict(Counter) for m in METHODS}
    for path,ip,out,finish in s.db.conn().execute('select path,ip,op,finish from api order by path'):
        v=path.split('/')
        if v[0]=='impl':
            if v[1]!='train':continue
            target=imp['/'.join(v[:4])]
        elif v[:2]==['ops','set']:target=ops['set'][int(v[2])*3]
        elif v[:2]==['ops','opt']:target=ops['opt'][pos(v[3],int(v[2]))]
        else:raise ValueError(path)
        target.update(calls=1,input=ip,output=out,length=int(finish=='length'))
    return imp,ops
def cost_series(s,kind,q,info=None):
    if info is None:info=rows(s,kind,q)
    assert len(info['tags'])==9*q
    imp,ops=records(s)
    used=set();seen=set();h=Counter();o=Counter();res=[]
    for j,tag in enumerate(info['tags']):
        o.update(ops[kind][j])
        if tag and tag.startswith('impl/')and tag not in used:
            assert imp[tag]['calls']==40,tag
            assert int(tag.split('/')[2])==j,(tag,j)
            used.add(tag);seen.add(tag.split('/')[-1])
            h.update(imp[tag])
        if j%9==8:
            item=dict(seed=s.seed,start=s.start,method=kind,rounds=(j+1)//9,opportunities=j+1,
                actual=len(used),unique=len(seen),inner_calls=h['calls'],writer_calls=o['calls'],inner_in=h['input'],inner_out=h['output'],
                writer_in=o['input'],writer_out=o['output'],inner_length=h['length'],writer_length=o['length'])
            item.update(tokens=h['input']+h['output']+o['input']+o['output'])
            if kind=='set':
                assert h['calls']==(j+1)*40 and o['calls']==(j+1)//3-1
            res.append(item)
    assert len(res)==q
    return res
def checkpoint(s,kind,q):
    p=s.p/'checkpoints'/f'{kind}-{q:03d}.json'
    if p.exists():return read(p)
    data=rows(s,kind,q);cost=cost_series(s,kind,q,data)[-1]
    assert len(data['docs'])==3 and all(0<len(doc)<=LIMIT for doc in data['docs'])
    result=dict(cost=cost,docs=data['docs'],tags=data['tags'],training=digest(read(ROOT/'training.json')))
    return seal(p,result)
def pair(s):
    return {m:checkpoint(s,m,21)['cost'] for m in METHODS}
def order(cost):
    return sorted(METHODS,key=lambda m:cost[m]['tokens'])
def calibrate():
    summary={}
    for name in STARTS:
        s=Study(SEEDS[0],name)
        cost=pair(s);lo,hi=order(cost)
        summary[name]=dict(primary=cost,lower=lo,upper=hi,ratio=cost[hi]['tokens']/cost[lo]['tokens'],
           projected_extra_blocks=round(21*(cost[hi]['tokens']/cost[lo]['tokens']-1)))
    return seal(ROOT/'seed1-budget.json',dict(calibrated_on=SEEDS[0],starts=summary,rule='3% or first crossing, nearest by cost only',extended=False))
def decision(s):
    assert s.seed in SEEDS[1:]
    info=read(ROOT/'seed1-budget.json')['starts'][s.start]
    costs=pair(s);lo,hi=order(costs);goal=costs[hi]['tokens']
    trace=[]
    q=21
    while True:
        path=s.p/'checkpoints'/f'{lo}-{q:03d}.json'
        if not path.exists():break
        here=read(path)['cost']['tokens'];trace.append([q,here])
        if here>=goal*.97:
            winner=min(trace,key=lambda t:(abs(t[1]-goal),t[0]))
            gap=abs(winner[1]-goal)/goal
            return dict(calibrated=info['lower'],observed=lo,goal=goal,trace=trace,chosen={hi:21,lo:winner[0]},
                     matched=gap<=.03,gap=gap,complete=True)
        if len(trace)>=2 and trace[-1][1]<=trace[-2][1]:
            raise RuntimeError('No cost increase, investigate')
        q+=1
    return dict(calibrated=info['lower'],observed=lo,goal=goal,trace=trace,extend=lo,rounds=q,complete=False)
def close_equal(s):
    # Require both arms to be finished before starting a token extension.
    costs=pair(s)
    cp={m:checkpoint(s,m,21)for m in METHODS}
    assert cp['set']['tags'][:3]==cp['opt']['tags'][:3]
    assert all(r['opportunities']==189 for r in costs.values())
    return seal(s.p/'equal.json',dict(costs=costs,hashes={m:digest(cp[m])for m in METHODS}))
def extend(seed,start):
    from launch import run
    s=Study(seed,start); close_equal(s)
    if seed==SEEDS[0]:raise ValueError('No extensions for seed 1')
    while True:
        guard()
        d=decision(s)
        if d['complete']:return seal(s.p/'match.json',d)
        n=d['rounds'];lo=d['extend']
        seal(s.p/'extension'/f'r{n:03d}.json',d)
        who=['set']if lo=='set'else ['0','1','2']
        if run([(seed,start,j,n)for j in who]):raise RuntimeError('Check extension logs')
        checkpoint(s,lo,n)
def costs(s):
    # Count each real API receipt once. The scored views can share computation.
    return [dict(arm=a,kind=k,calls=n,prompt=p,completion=t,tokens=p+t)for a,k,n,p,t in
            s.db.conn().execute('select arm,kind,count(*),sum(ip),sum(op) from api group by arm,kind order by 1,2')]
if __name__=='__main__':
    if sys.argv[1]=='calibrate':
        for start in STARTS:close_equal(Study(SEEDS[0],start))
        print(calibrate())
    if sys.argv[1]=='extend':print(extend(int(sys.argv[2]),sys.argv[3]))

