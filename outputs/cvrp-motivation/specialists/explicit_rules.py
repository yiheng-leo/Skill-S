"""Direct implementations of predeclared E/F instructions, independent of LLM output."""
import itertools
def cost(route,d):
    return sum(d[a][b] for a,b in zip([0]+route,route+[0]))
def compact(q,dem,d):
    left=set(range(1,len(dem))); routes=[]
    while left:
        anchor=min(left,key=lambda j:(-d[0][j],j))
        group=[anchor];left.remove(anchor);room=q-dem[anchor]
        for j in sorted(left,key=lambda j:(d[anchor][j],j)):
            if dem[j]<=room:
                group.append(j);left.remove(j);room-=dem[j]
        route=[]
        while group:
            _,j,k=min((d[(route[:k] or [0])[-1]][j]+d[j][(route[k:] or [0])[0]]-d[(route[:k] or [0])[-1]][(route[k:] or [0])[0]],j,k) for j in group for k in range(len(route)+1))
            route.insert(k,j);group.remove(j)
        while len(route)>2:
            new=min((route[:i]+route[i:k+1][::-1]+route[k+1:] for i in range(len(route)) for k in range(i+1,len(route))),key=lambda r:cost(r,d))
            if cost(new,d)>=cost(route,d)-1e-10: break
            route=new
        routes.append(route)
    return routes
def pairing(q,dem,d):
    left=set(range(1,len(dem))); routes=[]
    pairs=sorted((d[i][j]-d[0][i]-d[0][j],i,j) for i,j in itertools.combinations(sorted(left),2) if dem[i]+dem[j]<=q)
    for _,i,j in pairs:
        if i in left and j in left:
            routes.append([i,j]);left.difference_update((i,j))
    routes.extend([j] for j in sorted(left))
    while True:
        change=None;gain=1e-10
        for i,j in itertools.combinations(range(len(routes)),2):
            a,b=routes[i],routes[j];u=sorted(a+b);old=cost(a,d)+cost(b,d)
            for n in (1,2):
                for p in itertools.combinations(u,n):
                    r=[v for v in u if v not in p];p=list(p)
                    if len(r)>2 or sum(dem[v] for v in p)>q or sum(dem[v] for v in r)>q: continue
                    diff=old-cost(p,d)-cost(r,d)
                    if diff>gain: gain=diff;change=i,j,p,r
        if not change:break
        i,j,p,r=change;routes.pop(j);routes[i]=p
        if r:routes.append(r)
    while True:
        gain=1e-10;change=None
        for i,j in itertools.combinations(range(len(routes)),2):
            a,b=routes[i],routes[j]
            if sum(dem[v] for v in a+b)>q:continue
            for x,y in itertools.product((a,a[::-1]),(b,b[::-1])):
                diff=d[x[-1]][0]+d[0][y[0]]-d[x[-1]][y[0]]
                if diff>gain:gain=diff;change=i,j,x+y
        if not change:break
        i,j,r=change;routes.pop(j);routes[i]=r
    return routes
