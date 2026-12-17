"""Pure Python calculation, all inputs saved with study. Works offline."""
from pathlib import Path
import statistics as st,itertools,json,hashlib,csv,math
DIR=Path(__file__).resolve().parent
def read(f):return json.loads((DIR/f).read_text())
def sha(f):return hashlib.sha256((DIR/f).read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
avg=st.fmean
names=['initial','native','original','LR','SYN','joint']
families=['tsp','cvrp','bp']
keys=('U','within','global_gain','redraw','absolute','tsp','cvrp','bp','worst20','invalid','fixed','fixed_3rd','best_single')
def metrics(m,indices):
    assert len(m)==3 and all(len(x)==3 for x in m)
    out={};vals=[];fixed=[];actual=[];fix3=[];allmat=[]
    for j,f in enumerate(families):
        I=[i for i in indices if i//40==j]
        assert len(I)==len(indices)//3
        matrix=[[avg(r[i] for r in t) for i in I] for t in m]
        allmat+=list(zip(*matrix))
        curve=list(map(max,zip(*matrix)))
        vals.extend(curve)
        out[f]=avg(curve)
        fixed.append(max(map(avg,matrix)))
        for r in range(3):
            two=[[avg(w[i] for u,w in enumerate(t) if u!=r) for i in I] for t in m]
            family_scores=list(map(avg,two))
            for i,v in zip(I,zip(*two)):
                def chosen(scores):
                    return avg(m[k][r][i] for k in range(3) if scores[k]>=max(scores)-1e-9)
                actual.append(chosen(v));fix3.append(chosen(family_scores))
    u=avg(vals);single=max(map(avg,zip(*allmat)))
    out.update(U=u,within=u-avg(fixed),fixed=avg(fixed),global_gain=u-single,best_single=single,
               redraw=avg(actual)-avg(fix3),absolute=avg(actual),fixed_3rd=avg(fix3),
               worst20=avg(sorted(vals)[:len(vals)//5]),invalid=sum(r[i]==-100 for t in m for r in t for i in indices))
    assert out['within']>=-1e-8 and abs(u-avg(out[f] for f in families))<1.e-8
    return out
def means(rows):
    return {k:avg(r[k] for r in rows) for k in keys}
def contrast(rows,weights):
    d={s:{k:sum(q[a][k]*w for a,w in weights.items()) for k in keys} for s,q in rows.items()}
    def count(v):return [sum(x>1.e-9 for x in v),sum(abs(x)<=1.e-9 for x in v),sum(x< -1.e-9 for x in v)]
    ans={}
    for k in keys:
        a=[q[k] for q in d.values()];n=len(a)
        delta=avg(a);hw=st.stdev(a)*2.57058184/math.sqrt(n)
        ans[k]=dict(diff=delta,block=[avg(a[:3]),avg(a[3:])],paired95=[delta-hw,delta+hw],wtl=count(a),values=a,
                    loo=[avg(a[:i]+a[i+1:]) for i in range(n)])
    return ans
def summary(raw,teams,indices):
    by={}
    for s,q in teams.items():
        by[s]={}
        for arm in names:
            tags=q['tags'][arm]
            mat=[[raw[t]['scores'] for t in x] for x in tags]
            by[s][arm]=metrics(mat,indices)
    pairs={f'{a}-{b}':{a:1,b:-1} for a in names[2:] for b in ['original','native','initial'] if a!=b}
    pairs.update(LR_main={'LR':.5,'joint':.5,'SYN':-.5,'original':-.5},
                 SYN_main={'SYN':.5,'joint':.5,'LR':-.5,'original':-.5},
                 interaction={'joint':1,'original':1,'LR':-1,'SYN':-1})
    return dict(by_seed=by,means={a:means([v[a] for v in by.values()]) for a in names},
                contrasts={k:contrast(by,v) for k,v in pairs.items()})
def main():
    p=read('frozen.json');z=read('scores.json');deck=read('instances.json')
    assert sha('frozen.json')==z['frozen'] and sha('training-lock.json')==p['train']
    assert read('training-lock.json')['cases']==digest(deck)
    assert [c['id'] for c in deck['cases']]==z['ids'] and len(set(z['ids']))==120
    assert all(sha(f)==h for f,h in p['code'].items()) and set(z['rows'])==set(p['jobs'])
    assert [c['family'] for c in deck['cases']]==[f for f in families for _ in range(40)]
    curves={};admit={};detail=[]
    for s,q in p['teams'].items():
        for a in names:
            for j,text in enumerate(q['texts'][a]):
                assert q['tags'][a][j]==[f"lace-rounds-v1-test/{s}/{j}/{r}/{digest(text)[:24]}" for r in (1,2,3)]
        for a in names[2:]:
            f=f'history/{s}/{a}/g5.json'
            assert sha(f)==p['history'][s+'/'+a]
            v=read(f)
            assert len(v['rounds'])==6 and len(v['members'])==18
            ids={t['id']:t for t in v['members']}
            assert set(q['ids'][a])==set(v['rounds'][-1]['ids'])
            assert [ids[i]['skill'] for i in q['ids'][a]]==q['texts'][a]
            curves.setdefault(a,[]).append([t['selection'] for t in v['rounds']])
            for i,c in enumerate(v['members'][3:],3):
                g=i//3; op=c['operator'];mid=c['id']
                prev=v['rounds'][g-1]['ids'];now=v['rounds'][g]['ids']
                assert set(c['parents'])<=set(prev)
                changed=c['skill'] not in [ids[k]['skill'] for k in prev]
                accepted=mid in now
                final=mid in q['ids'][a]
                invalid=any(-100 in k for k in (c['design_both'],c['selection']))
                data=admit.setdefault(a,{}).setdefault(op,dict(attempts=0,novel=0,in_round=0,at_end=0))
                for name,flag in zip(data,[1,changed,accepted,final]):data[name]+=int(flag)
                detail.append([s,a,g,mid,op,','.join(c['parents']),int(changed),int(accepted),int(final)])
    assert len(detail)==360
    d=summary(z['rows'],p['teams'],range(120))
    d['curves']={a:dict(runs=v,mean=list(map(avg,zip(*v))),sd=list(map(st.stdev,zip(*v)))) for a,v in curves.items()}
    d['operators']=admit
    d['case_halves']={str(j):summary(z['rows'],p['teams'],[i for i in range(120) if (i//4)%2==j])['means'] for j in range(2)}
    for a in names:
        v=d['means'][a]
        print(a,*(round(v[k],4)for k in keys[:10]),flush=True)
    for n,c in d['contrasts'].items():
        print(n,round(c['U']['diff'],4),c['U']['wtl'],*[round(c[k]['diff'],4) for k in ('within','redraw','absolute')],flush=True)
    (DIR/'results.json').write_text(json.dumps(d,indent=1,allow_nan=False))
    with (DIR/'sets.csv').open('w',encoding='utf-8-sig',newline='') as h:
        w=csv.writer(h);w.writerow(['seed','arm','skill_ids',*keys])
        for s,q in d['by_seed'].items():
            for k,v in q.items():w.writerow([s,k,','.join(p['teams'][s]['ids'].get(k,[])),*[v[a] for a in keys]])
    with (DIR/'operators.csv').open('w',encoding='utf-8-sig',newline='') as h:
        w=csv.writer(h);w.writerow(['seed','arm','generation','id','op','parents','different_from_team','admitted','in_final']);w.writerows(detail)
if __name__=='__main__':main()
