"""Fixed-rule packing diagnostic. No search, candidate edits or added baseline selection."""
import core as c
from core import env
from collections import Counter
from statistics import fmean
import csv
def first_fit(item,bins):
    return [0]*len(bins) # first feasible open bin, then fresh if none
def certificate(case):
    # With threshold a, any item bigger than C-a cannot share with an item >=a,
    # and cannot share with another > C-a. Volume lower-bounds the bins for [a,C-a].
    w,C=case['items'],case['capacity']
    return max(sum(t>C-a for t in w)+(sum(t for t in w if a<=t<=C-a)+C-1)//C for a in range(C//2+1))
def verify():
    output=[]
    for split,items in [('design',env.CASES['design']),('selection',env.CASES['selection']),
                        ('progress',c.panel(1)),('confirmation',c.panel())]:
        for v in items:
            if v['family']!='bp':continue
            bf=env.evaluation.reference_cost(v)
            route=[];ff=env.evaluation.objective(v,first_fit,record=route)
            assert env.evaluation.replay_cost(v,route)==ff
            bound=certificate(v)
            assert min(bf,ff)>=bound
            output.append(dict(split=split,case=v['id'],group=v['group'],n=len(v['items']),best_fit=bf,first_fit=ff,
                volume_bound=bound,certified_best_fit=int(bf==bound),better_first_fit=int(ff<bf),
                score=100*(bf/ff-1)))
        rs=[r for r in output if r['split']==split]
        print(split,len(rs),sum(v['certified_best_fit']for v in rs),'certified optimal, First Fit vs Best Fit W T L',
              *(sum(np(r['first_fit'],r['best_fit']) for r in rs)for np in (int.__lt__,int.__eq__,int.__gt__)),
              'score',round(fmean(z['score'] for z in rs),4))
    path=c.HERE/'tables'/'bin_packing_reference.csv'
    with path.open('w',newline='')as f:
        w=csv.DictWriter(f,fieldnames=output[0]);w.writeheader();w.writerows(output)
if __name__=='__main__':verify()
