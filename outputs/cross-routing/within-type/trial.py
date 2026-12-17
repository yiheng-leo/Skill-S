import csv,itertools,json,math,sys
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'shared-demand'))
from search import ref,routes_for,candidates
specs=list(itertools.product(('near','far'),(-.35,0,.35),('append','reverse')))
names=list(ref.names)+[candidates[4]]+[f'{s} seed / radial {r} / {e}' for s,r,e in specs]
def radial(d,dem,cap,closed,s,r,e):
    left=set(range(1,len(dem)));total=0
    while left:
        j=min(left,key=lambda j:((1 if s=='near' else -1)*d[0][j],j))
        path=[];space=cap
        while True:
            path.append(j);left.remove(j);space-=dem[j]
            can=[k for k in left if dem[k]<=space]
            if not can:break
            j=min(can,key=lambda k:(d[j][k]+r*d[0][k],k))
        if e=='reverse':
            # Improve within each trip by segment reversals; use actual terminal condition.
            while True:
                gain=1e-9;move=None
                for i in range(len(path)-1):
                    a=path[i-1] if i else 0;b=path[i]
                    for h in range(i+1,len(path)):
                        c=path[h];v=d[a][b]-d[a][c]
                        if closed or h+1<len(path):
                            end=path[h+1] if h+1<len(path) else 0
                            v+=d[c][end]-d[b][end]
                        if v>gain:gain=v;move=(i,h)
                if move is None:break
                i,h=move;path[i:h+1]=path[i:h+1][::-1]
        total+=sum(d[a][b] for a,b in zip([0]+path,path))+closed*d[path[-1]][0]
    return total
def evaluate(seed,ids,filename):
    v=np.empty((3,3,24,len(ids)))
    with (root/filename).open('w') as f:
        w=csv.writer(f);w.writerow(['problem','type','seed',*[names[k] for k in ids]])
        for fam,g,i,p,dem in ref.batch(seed):
            d=[[math.dist(a,b) for b in p] for a in p];cap=len(p)-1 if fam==0 else 40;closed=fam!=2
            base=ref.solve(p,dem,fam);routes=routes_for(d,dem,cap,closed,4)
            assert sorted(sum(routes,[]))==list(range(1,len(dem))) and all(sum(dem[j] for j in z)<=cap for z in routes)
            base.append(sum(sum(d[a][b] for a,b in zip([0]+z,z))+closed*d[z[-1]][0] for z in routes))
            vals=[base[k] if k<10 else radial(d,dem,cap,closed,*specs[k-10]) for k in ids]
            v[fam,g,i]=vals;w.writerow([ref.families[fam],ref.types[fam][g],seed+i,*vals])
    return v
def stats(a):
    win=np.isclose(a,a.min(-1,keepdims=True),atol=1e-9,rtol=0)
    return (win&(win.sum(-1,keepdims=True)==1)).sum(2)
def rank(a):
    w=stats(a)/a.shape[2];mix=w[2,:2,1:]
    # Reward two distinct winners in each ordinary open cell, and broad specialization.
    objectives=[w[0,:,0].min()/.8,w[1,:2,1].min()/.7,w[1:,2,3].min()/.65,
                np.sort(mix,axis=1)[:,-2].min()/.25,mix[:,1].mean()/.18]
    return min(objectives),sum(min(x,1.3) for x in objectives)
if __name__=='__main__':
    v=evaluate(1171000,list(range(len(names))),'discovery.csv')
    _,ids=max((rank(v[...,[8,p,c,9]]),[8,p,c,9]) for p,c in itertools.permutations([k for k in range(len(names)) if k not in (8,9)],2))
    (root/'selection.json').write_text(json.dumps({'ids':ids,'labels':[names[k] for k in ids],'counts':stats(v[...,ids]).tolist()},indent=2));print(ids,flush=True)
    vals=[evaluate(s,ids,'confirmation-'+str(i)+'.csv') for i,s in enumerate((1181000,1191000),1)]
    print('batches',[stats(z).tolist() for z in vals],flush=True)
    a=np.concatenate(vals,axis=2);print('all',stats(a).tolist())
    print('best fixed oracle gap',np.round((100*(a/a.min(-1,keepdims=True)-1)).mean(2).min(-1),2))
