"""Offline paired diagnostics with no model or evaluator imports."""
import ast,collections,csv,hashlib,json,itertools,statistics,sys
from statistics import fmean as avg,stdev as sd
from pathlib import Path
D=Path(__file__).resolve().parent
def get(p):return json.loads(Path(p).read_text())
def key(t):return (-t['design'].count(-100),statistics.mean(t['design']))
def valid(t):return -100 not in t['design']
def stats(x):return dict(n=len(x),mean=avg(x) if x else None,sd=sd(x) if len(x)>1 else None,values=x)
def delta(x):
    return dict(stats(x),win=sum(t>1.e-8 for t in x),loss=sum(t< -1.e-8 for t in x))
def tree(src):
    try:return ast.dump(ast.parse(src))
    except (ValueError,SyntaxError,RecursionError):return 'bad:'+src
def isgood(z,n):
    return valid(z[z[n-1]['kept']-1]) and -100 not in z[n-1]['selection']
def s(z,n):return avg(z[n-1]['selection'])
def profile(z,n):
    t=z[n-1];w=z[t['kept']-1]
    return [avg(t['design']),avg(w['design']),s(z,n)]
def replay(xs,r,d):
    def choose(p):
        q=[v[v[d-1]['kept']-1] for v in p]
        top=max(key(i) for i in q)
        return avg(s(x,d) for x,t in zip(p,q) if key(t)==top)
    return avg(choose(p) for p in itertools.combinations(xs,r))
def main():
    p=get(D/'inner-design.json');blocks=p['blocks'];a0=list(p['texts']);families=p['families']
    data={(b,a,f):get(D/'pilot'/str(b)/a/(f+'.json'))for b,a,f in itertools.product(blocks,a0,families)}
    depth=min(map(len,data.values()))
    for (b,a,f),z in data.items():
        for i,t in enumerate(z):
            assert t['kept']==1+max(range(i+1),key=lambda j:key(z[j]))
            assert len(t['design'])==28 and len(t['selection'])==12
            if t['kept']!=i+1:assert z[t['kept']-1]['selection']==t['selection']
    out={'depth':depth,'trajectories':len(data),'arms':{},'contrasts':{},'replay':{}}
    print(len(data),'complete through',depth,'total',sum(map(len,data.values())))
    curves=[]
    for a in a0:
        ds={}
        for g in [families]+[[f]for f in families]:
            label=g[0] if len(g)==1 else 'overall'
            zs=[[data[b,a,f] for f in g]for b in blocks];x=sum(zs,[])
            rows=[]
            for n in range(1,depth+1):
                v=[[avg(col) for col in zip(*(profile(z,n) for z in group))]for group in zs]
                cur,held,sel=map(lambda col:stats(list(col)),zip(*v))
                rows.append(dict(n=n,current=cur,kept=held,selection=sel,
                    changed=sum(z[n-1]['design']!=z[0]['design'] for z in x),
                    different_code=sum(z[n-1]['source']!=z[0]['source']for z in x),
                    different_logic=sum(tree(z[n-1]['source'])!=tree(z[0]['source']) for z in x),
                    improved=sum(z[n-1]['kept']==n for z in x) if n>1 else None,
                    errors=sum(not isgood(z,n)for z in x)))
                for b,line in zip(blocks,v):
                    curves.append([a,label,n,b,*line])
            ds[label]=dict(curve=rows)
            if depth>=2:
                v2=rows[1]['selection']['values'];vn=rows[-1]['selection']['values']
                ds[label]['paired']=delta([q-p for p,q in zip(v2,vn)])
                ds[label]['changes']=delta([s(z,depth)-s(z,2) for z in x])
                ds[label]['both_valid']=delta([s(z,depth)-s(z,2) for z in x if isgood(z,depth) and isgood(z,2)])
                ds[label]['repairs']=sum(isgood(z,depth) and not isgood(z,2) for z in x)
                ds[label]['failures_after_valid']=sum(isgood(z,2) and not isgood(z,depth) for z in x)
        out['arms'][a]=ds
        u=ds['overall']
        print(a,'means',[(i+1,round(z['selection']['mean'],3),z['errors']) for i,z in enumerate(u['curve'])if i in (0,1,4,9,19)],'change',u['changes']['win'],u['changes']['loss'],'valid',u['both_valid']['n'],u['both_valid']['mean'])
    for pair in ['A','B','pooled']:
        v=[]
        for b in blocks:
            v.append(avg((s(data[b,a+'-flex',f],depth)-s(data[b,a+'-flex',f],2))-
              (s(data[b,a+'-strict',f],depth)-s(data[b,a+'-strict',f],2))for a in ('AB' if pair=='pooled' else pair) for f in families))
        out['contrasts'][pair]=delta(v)
    for cost,comb in [(10,[(1,10),(2,5),(5,2)]),(20,[(1,20),(2,10),(4,5)])]:
        if depth<cost:continue
        for r,d in comb:
            tab={a:{f:replay([data[b,a,f] for b in blocks],r,d) for f in families}for a in a0}
            value=avg(t for a in tab.values() for t in a.values())
            out['replay'][f'{r}x{d}']=dict(overall=value,details=tab)
            print(cost,r,d,round(value,3))
    with open(D/'inner-curves.csv','w',newline='')as f:
        w=csv.writer(f);w.writerow(['text','problem','draft','seed','current_design','retained_design','retained_selection']);w.writerows(curves)
    (D/'pilot_scores.json').write_text(json.dumps(out,indent=1,allow_nan=False))
if __name__=='__main__':main()
