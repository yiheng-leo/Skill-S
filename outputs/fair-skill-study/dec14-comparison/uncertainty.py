"""Paired crossed resampling of seeds and stratified examples. No training or new instances."""
from common import *
from summarize import scores,picks,done,analyze
import numpy as np
from itertools import product
def compute(arms=ARMS):
    panels=np.array([[scores(a,s)for s in SEEDS]for a in arms],float)
    assert panels.shape==(len(arms),6,3,3,120)
    avg=panels.mean(axis=3)
    top=avg.max(axis=2)
    pre=np.array([[picks(a,s)for s in SEEDS]for a in arms])
    routed=np.take_along_axis(avg,pre[:,:,None,:],axis=2)[:,:,0,:]
    cases=read(BASE/'instances.json')['cases']
    strata={}
    for j,r in enumerate(cases):strata.setdefault((r['family'],r['size'],r['group']),[]).append(j)
    assert len(strata)==12 and all(len(v)==10 for v in strata.values())
    rng=np.random.default_rng(14122026)
    def eval_w(w,seed_w):
        setv=w@top.reshape(-1,120).T/120
        text=w@routed.reshape(-1,120).T/120
        f=0
        for start in (0,40,80):
            mid=slice(start,start+40)
            fm=w[:,mid]@avg[:,:,:,mid].reshape(-1,40).T/120
            f=f+fm.reshape(len(w),-1,3).max(axis=2)
        val=np.stack([setv,setv-f,text],axis=2).reshape(len(w),len(arms),6,3)
        return (val*seed_w[:,None,:,None]).sum(axis=2)/6
    blocks=[]
    for _ in range(100):
        weights=np.empty((100,120))
        for ix in strata.values():
            weights[:,ix]=rng.multinomial(10,[.1]*10,size=100)
        sw=rng.multinomial(6,[1/6]*6,size=100)
        blocks.append(eval_w(weights,sw))
    val=np.concatenate(blocks,axis=0)
    point=eval_w(np.ones((1,120)),np.ones((1,6)))[0]
    test=analyze(arms,SEEDS)
    delta={}
    for i,a in enumerate(arms):
        if i==0:continue
        scores_by_key={}
        for j,k in enumerate(('U','within','routed')):
            b=val[:,0,j]-val[:,i,j]; gap=point[0,j]-point[i,j]
            z=np.array(test['vs_joint'][a][k]['vals'])
            assert abs(gap-z.mean())<1e-8 and len(b)==10000
            loo=[float(np.delete(z,u).mean())for u in range(6)]
            signs=np.array(list(product([1,-1],repeat=6)))
            test_stat=(signs*z).mean(axis=1)
            scores_by_key[k]=dict(mean=float(gap),resampled=np.quantile(b,[.025,.975]).tolist(),
                loo_range=[min(loo),max(loo)],paired_signflip=float(np.mean(abs(test_stat)>=abs(gap)-1e-10)))
        delta[a]=scores_by_key
    return delta
if __name__=='__main__':
    complete=len(done())==6
    z=compute(ARMS if complete else ARMS[:2])
    if complete:write(HERE/'uncertainty.json',z)
    print(json.dumps(z))

