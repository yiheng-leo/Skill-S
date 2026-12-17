"""Recompute the score and receipt checks from the actual local records, with no paid model use."""
from account import *
import numpy as np,re
def check_impl(s,tag,replay=False):
    r=s.get(tag)
    _,phase,index,suffix=tag.split('/')
    assert suffix==digest(r['skill'])[:24] and tag==r['tag']
    assert len(r['skill'])<=LIMIT
    for k,f in enumerate(F):
        trials=r['trials'][f]
        assert len(trials)==20
        for n,t in enumerate(trials,1):
            path=f'{tag}/{f}/{n:02d}'
            sig,ip,out,data=s.db.one('select sig,ip,op,data from api where path=?',(path,))
            row=unpack(data);payload=row['request'];response=row['completion']
            assert sig==digest(payload)==row['signature']
            assert payload['model']==env.MODEL and payload['max_tokens']==CODE_MAX
            assert payload['seed']==int(digest(['r17',s.seed,[phase,int(index),f,n]])[:7],16)
            assert payload['messages'][-1]['content']==c.inner.prompt(r['skill'],f,trials[n-2]if n>1 else None)
            assert ip==response['usage']['prompt_tokens'] and out==response['usage']['completion_tokens']
            assert t['source']==env.strip_fence((response['choices'][0]['message'].get('content')or '').strip())
            key=digest(('design',f,t['source']))
            z=unpack(s.db.one('select data from scores where k=?',(key,))[0])
            assert t['design']==z['scores']
            if replay:check_cases(z,'design',f)
        def order(a):
            return (a['design'].count(-100),-fmean(a['design']),a['iteration'])
        win=min(trials,key=order)
        assert r['selected'][f]==win['iteration'] and r['design'][k::2]==win['design']
        assert r['sources'][f]==(win['source'] if win['design'].count(-100)<28 else '')
        for sp in ['selection']+(['test'] if phase=='readout' else []):
            key=digest((sp,f,r['sources'][f]))
            z=unpack(s.db.one('select data from scores where k=?',(key,))[0])
            if sp=='selection':assert z['scores']==r[sp][k::2]
            check_cases(z,sp,f)
def check_cases(z,sp,f):
    assert len(z['scores'])==len(CASES[sp][f])
    for i,row in enumerate(z['raw']):
        if 'error'in row:assert z['scores'][i]==-100
        else:
            case=CASES[sp][f][i]
            cost=env.evaluation.replay_cost(case,row['actions'])
            assert abs(cost-row['cost'])<1e-10 and abs(z['scores'][i]-100*(REFERENCES[sp][f][i]/cost-1))<1e-8
def check_proposals(s):
    stats=Counter()
    for path,ip,out,finish,data in s.db.conn().execute("select path,ip,op,finish,data from api where kind='operator'"):
        obj=unpack(data);p=obj['request'];u=obj['completion']['usage']
        assert ip==u['prompt_tokens']and out==u['completion_tokens']and p['model']==env.MODEL
        assert obj['signature']==digest(p)
        msg=p['messages'][-1]['content']
        assert CONTEXT in msg and 'Optional algorithm-design suggestion available equally' not in msg
        assert 'For visible remaining work, consider several feasible first actions' not in msg
        if path.startswith('ops/set/'):
            i=int(path.split('/')[-1])
            assert msg.startswith(OPS[set20.schedule(i)])and p['max_tokens']==2400
            value=obj['completion']['choices'][0]['message']['content'] or ''
            stats['proposals']+=1
            stats['exact_headings']+=all(h.lower()in value.lower() for h in HEADINGS)
            stats['truncated']+=finish=='length'
    return stats
def verify_set(s,q):
    old=[];hist=[]
    for g in range(q):
        doc=read(s.p/'set'/f'g{g:03d}.json')
        for m in doc['added']:
            if m['slot']!=0:
                limit=max(1,g*3)
                assert int(m['donor'][1:])<=limit
                assert all(z<56 for z in m['design_rows'])
                assert all(z%2==F.index(m['family'])for z in m['design_rows'])
            assert all(s.get(t)['skill']==m['skill']for t in m['tags'])
            assert m['values']==set20.cube(s,[m])[0].tolist()
        hist.extend(doc['added'])
        computed=set20.retain(s,old+doc['added'])
        assert all(doc[k]==v for k,v in computed.items())
        old=[hist[int(k[1:])-1]for k in doc['ids']]
def check_single(s,phase='startup',deep=False):
    out={}
    tags=[x[0] for x in s.db.conn().execute('select tag from roll order by tag')]
    for t in tags:
        if phase=='startup' and not (t.startswith('impl/train/000')and int(t.split('/')[2])<3):continue
        check_impl(s,t,replay=deep or t.startswith('impl/readout/'))
    out['rolls']=len(tags);out['writing']=dict(check_proposals(s))
    if phase=='complete':
        f=read(s.p/'freeze.json')
        for name in f['refs']:
            m,q=name.split('-');q=int(q)
            if m=='set':verify_set(s,q)
            cp=checkpoint(s,m,q)
            rows_=rows(s,m,q)
            assert cost_series(s,m,q,rows_)[-1]==cp['cost']and f['docs'][name]==cp['docs']==rows_['docs']
            assert len(cp['tags'])==q*9
        both=read(s.p/'equal.json')
        assert all(both['costs'][m]['opportunities']==189 for m in METHODS)
        if s.seed==SEEDS[0]:assert set(f['plans'])=={'equal'} and not (s.p/'extension').exists()
        else:assert read(s.p/'match.json')==decision(s)
        out['physical']=costs(s)
        out['readout_hash']=digest(read(s.p/'readout.json'))
        out['passed']=True
        seal(s.p/'audit.json',out)
    return out
if __name__=='__main__':
    for a in STARTS:
        s=Study(int(sys.argv[1]),a)
        print(s.seed,a,check_single(s,sys.argv[2],deep='--deep'in sys.argv))

