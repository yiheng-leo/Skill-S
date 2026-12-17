"""Freeze a demand-sensitive rule on discovery maps; compare it with unchanged ready-v1 rules."""
import sys,csv,json,math,itertools
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'ready-version1'))
import experiment as ref
old=[8,1,0]
candidates=['Largest first · best fit','Largest first · saved distance','Scarce partner first','Highest saving pair','Highest saving · partner swaps','Nearest three · best fit']
def routes_for(d,dem,cap,closed,mode):
    def path(r):
        return sum(d[a][b] for a,b in zip([0]+r,r))+closed*d[r[-1]][0] if r else 0.
    def orient(i,j):
        return min(([i,j],[j,i]),key=lambda r:(path(r),r))
    left=set(range(1,len(dem)))
    if mode in (3,4):
        pairs=[]
        for i,j in itertools.combinations(sorted(left),2):
            if dem[i]+dem[j]<=cap:
                r=orient(i,j);saving=path([i])+path([j])-path(r)
                if saving>0:pairs.append((-saving,r))
        blocks=[]
        for _,r in sorted(pairs):
            if all(j in left for j in r):
                blocks.append(r);left.difference_update(r)
        blocks.extend([j] for j in sorted(left))
        if mode==4:
            while True:
                change=None;gain=1e-9
                for i,j in itertools.combinations(range(len(blocks)),2):
                    a,b=blocks[i],blocks[j];u=a+b;oldcost=path(a)+path(b)
                    for partner in range(1,len(u)):
                        x=orient(u[0],u[partner]);y=[v for v in u if v not in x]
                        if len(y)==2:y=orient(*y)
                        if any(sum(dem[v] for v in r)>cap for r in (x,y)):continue
                        improvement=oldcost-path(x)-path(y)
                        if improvement>gain:gain=improvement;change=i,j,x,y
                if not change:break
                i,j,x,y=change;blocks.pop(j);blocks[i]=x
                if y:blocks.append(y)
        routes=[]
        while blocks:
            r=[];free=cap
            while True:
                options=[(d[r[-1] if r else 0][b[0]],tuple(b),i) for i,b in enumerate(blocks) if sum(dem[j] for j in b)<=free]
                if not options:break
                _,_,i=min(options);b=blocks.pop(i);r+=b;free-=sum(dem[j] for j in b)
            routes.append(r)
        return routes
    rs=[]
    while left:
        r=[];free=cap
        while True:
            choices=[j for j in left if dem[j]<=free]
            if not choices:break
            cur=r[-1] if r else 0
            if mode==5:
                near=sorted(choices,key=lambda j:(d[cur][j],j))[:3];j=min(near,key=lambda j:(-dem[j],d[cur][j],j))
            elif not r:
                def priority(j):
                    count=sum(k!=j and dem[k]+dem[j]<=cap for k in left)
                    return (count if mode==2 else 0,-dem[j],-d[0][j],j)
                j=min(choices,key=priority)
            elif mode==0:j=min(choices,key=lambda j:(-dem[j],d[cur][j],j))
            else:j=min(choices,key=lambda j:(d[cur][j]-d[0][j],j))
            r.append(j);free-=dem[j];left.remove(j)
        rs.append(r)
    return rs
def evaluate(seed,phase,ids):
    rows=[]
    with (root/(phase+'.csv')).open('w') as stream:
        out=csv.writer(stream);out.writerow(['problem','type','seed',*ref.names,*[candidates[k] for k in ids]])
        for f,g,i,p,dem in ref.batch(seed):
            d=[[math.dist(a,b) for b in p] for a in p];cap=len(p)-1 if f==0 else 40
            vals=ref.solve(p,dem,f)
            for k in ids:
                routes=routes_for(d,dem,cap,f!=2,k)
                assert sorted(sum(routes,[]))==list(range(1,len(p))) and all(sum(dem[j] for j in r)<=cap for r in routes)
                assert f!=0 or len(routes)==1
                vals.append(sum(sum(d[a][b] for a,b in zip([0]+r,r))+(f!=2)*d[r[-1]][0] for r in routes))
            out.writerow([ref.families[f],ref.types[f][g],seed+i,*vals]);rows.append((f,g,i,vals))
    v=np.empty((3,3,24,len(rows[0][-1])))
    for f,g,i,s in rows:v[f,g,i]=s
    return v
def wins(v,idx):
    a=v[...,old+[idx]]; w=np.isclose(a,a.min(-1,keepdims=True),atol=1e-9,rtol=0)
    return w&(w.sum(-1,keepdims=True)==1)
if __name__=='__main__':
    v=evaluate(961000,'discovery',range(len(candidates)))
    def rank(k):
        w=wins(v,9+k).sum(2);h=w[1:,2,3];u=w[1:,0,3]
        return (min(min(h),min(24-u)),min(h-u),sum(h))
    k=max(range(len(candidates)),key=rank)
    (root/'selection.json').write_text(json.dumps({'winner':candidates[k],'index':k,'discovery':{s:wins(v,9+j).sum(2).tolist() for j,s in enumerate(candidates)}},indent=2))
    print('Selected',candidates[k],flush=True)
    for i,s in enumerate((971000,981000),1):
        v=evaluate(s,'confirmation-'+str(i),[k]);print(i,wins(v,9).sum(2).tolist(),flush=True)
