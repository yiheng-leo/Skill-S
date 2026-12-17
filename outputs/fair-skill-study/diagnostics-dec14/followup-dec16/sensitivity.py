"""Decompose the observed gain by known problem types. No model or program execution."""
from statistics import fmean
import sys
import trial as t
from trial import c,env,HERE,metrics_abc as met,lock
import regroup,scoring
import numpy as np

def measure(x):
    x=np.array(x,dtype=float)
    assert x.shape==(3,3,120)
    r,_=met.evaluate(x,np.zeros((3,3,36)))
    cube=x.reshape((3,3,3,10,4))
    def fixed_on_group(u):
        return u.mean(-2)
    y=fixed_on_group(cube)
    groups=float(y.mean(1).max(0).mean())
    held=fmean(float(met.choose(np.delete(y,i,1).mean(1),y[:,i]).mean())for i in range(3))
    z={k:r[k]for k in ['set','fixed','gain','held_set','held_fixed','held_gain']}
    for key,new in [('',groups),('held_',held)]:
        a=z[key+'set']
        b=z[key+'fixed']
        z[key+'grouped']=new
        z[key+'within']=a-new
        z[key+'between']=new-b
        assert abs(z[key+'within']+z[key+'between']-z[key+'gain'])<1e-9
    assert min(z['within'],z['between'])>-1e-9
    return z

def tests():
    # Type winners are perfect, no residual within groups.
    x=np.zeros((3,3,120))
    for i in range(120):x[(i%4)%3,:,i]=3
    z=measure(x)
    assert z['within']==z['held_within']==0 and z['grouped']==3 and z['between']==1.5
    # Each ten-case group splits its wins across two distinct slots.
    for i in range(120):
        x[:,:,i]=0
        x[(i//4)%2,:,i]=4
    z=measure(x)
    assert z['between']==z['held_between']==0 and z['within']==z['held_within']==2
    assert measure(np.ones_like(x))['within']==0
    v=np.random.default_rng(997).integers(-5,7,(3,3,120))
    v[2,1,20:32]=-100
    z=measure(v)
    r=[];h=[]
    for j in range(3):
        for cell in range(4):
            group=v[:,:,40*j+cell:40*j+40:4]
            r.append(max(g.mean()for g in group))
            for i in range(3):
                pairs=[(np.delete(b,i,0).mean(),b[i].mean())for b in group]
                h.append(fmean(b for a,b in pairs if a>=max(c for c,_ in pairs)-met.EPS))
    assert abs(z['grouped']-fmean(r))<1e-8 and abs(z['held_grouped']-fmean(h))<1e-8
    print('Verified constant, within-type, between-type and repeated-draw scores.')

def main(stage):
    assert stage in ('confirm','abc')
    base=stage=='abc'
    seeds=c.SEEDS if base else t.CONF
    panel=c.panel() if base else t.panel(seeds[0])
    for k,f in enumerate(met.F):
        cases=panel[40*k:40*k+40]
        types=[(v['size'],v['group'])for v in cases]
        assert all(v['family']==f for v in cases) and len(set(types))==4 and types==types[:4]*10
    first,second=('set','opt') if base else (t.read(HERE/'choice.json')['method'],'informed')
    rows=[];contrasts=[]
    for b in (c.BUDGETS if base else (36,)):
        t.guard()
        raw={s:dict(regroup.data(stage,s,b))for s in seeds}
        for penalty in (-100,-25):
            by={}
            for s,items in raw.items():
                for method,orig in items.items():
                    z=np.where(orig==-100,penalty,orig)
                    vals=measure(z)
                    by[s,method]=vals
                    rows.append(dict(stage=stage,budget=b,penalty=penalty,seed=s,method=method,**vals))
            means={}
            for m in (first,second):
                a=np.array([raw[s][m].mean(1).reshape(3,3,40)for s in seeds])
                means[m]=a
            cross=met.crossed(means[first],means[second],seed=11566+b) if penalty==-100 else {}
            for k in by[seeds[0],first]:
                y=np.array([by[s,first][k]-by[s,second][k] for s in seeds])
                d=(y.sum()-y)/(len(seeds)-1)
                lo,hi=cross.get(k,('',''))
                contrasts.append(dict(stage=stage,budget=b,penalty=penalty,first=first,second=second,
                   metric=k,omit_min=float(d.min()),omit_max=float(d.max()),boot_low=lo,boot_high=hi,**met.paired(y)))
            if penalty==-100:
                for name in (first,second):
                    print(b,name,' '.join(f"{k} {fmean(by[s,name][k]for s in seeds):+.3f}"
                           for k in ('gain','between','within','held_gain','held_within')))
    groups=list(scoring.subsets(rows,('stage','budget','penalty','method')))
    for label,table in [('seeds',rows),('summary',groups),('pairs',contrasts)]:
        scoring.out('sensitivity_'+stage+'_'+label,table)

if __name__=='__main__':
    tests()
    if len(sys.argv)>1:
        t.guard()
        lock(HERE/'sensitivity.json',dict(main=env.digest(t.verify()),source=c.sha(HERE/'sensitivity.py'),plan=c.sha(HERE/'sensitivity.md')))
        main(sys.argv[1])
