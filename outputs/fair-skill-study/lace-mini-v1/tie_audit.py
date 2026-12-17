"""What can a large rank difference actually tell us? Training-only. No new LLM calls."""
from select_teams import *
from itertools import permutations
from statistics import fmean
def strict(scores):
    order=np.argsort(-scores,axis=0,kind='stable')
    return np.argsort(order,axis=0)+1
def diagnostic(seed):
    old,m=base.start(seed)
    pool=distinct(old+m[-3:]);a=prior.data(pool).mean(1)
    orig=ranks(a);order=strict(a)
    tie=(np.sort(a,axis=0)[-1]-np.sort(a,axis=0)[-2]<1e-9)
    b=prior.data(old)[:,:,:84]
    x=b.mean(1)
    before=strict(x)
    pairs=[]
    for i,j in combinations(range(3),2):
        diff=x[i]-x[j]
        pairs.append(dict(pair=[old[i]['id'],old[j]['id']],gap=float(np.abs(ranks(x)[i]-ranks(x)[j]).mean()),
            strictgap=float(np.abs(before[i]-before[j]).mean()),
            avg_wins=[int((diff>1e-9).sum()),int((diff< -1e-9).sum()),int((np.abs(diff)<=1e-9).sum())],
            stable_wins=[int((b[i].min(0)>b[j].max(0)+1e-9).sum()),int((b[j].min(0)>b[i].max(0)+1e-9).sum())]))
    # All orderings, all possible trios. Only identity used for resolving tied objective values.
    inds=list(combinations(range(len(pool)),3))
    scores=np.array([prior.rank([pool[j] for j in idx]) for idx in inds])
    def team(rank):
        v=rank[np.asarray(inds)].min(1).mean(1)
        k=max(range(len(inds)),key=lambda j:(scores[j,0],-v[j],scores[j,1],scores[j,2]))
        return ','.join(pool[j]['id'] for j in inds[k])
    result=Counter()
    for perm in permutations(range(len(pool))):
        order2=strict(a[list(perm)])[np.argsort(perm)]
        result[team(order2)]+=1
    return dict(all_six_equal=[int((np.ptp(b.reshape(-1,84),axis=0)[i::3]<=1e-9).sum())for i in range(3)],
        tied_best_by_family=[int(tie[i::3].sum()) for i in range(3)], top_pairs=pairs,
        strict_team=team(order),midrank_team=team(orig),strict_teams_over_all_pool_orders=dict(result))
def main():
    d={str(s):diagnostic(s) for s in SEEDS}
    lock_json(OUT/'tie-audit.json',d)
    print('All six equal out of 168/family',np.sum([q['all_six_equal'] for q in d.values()],axis=0))
    print('Number of different selected trios over input order',[(s,len(q['strict_teams_over_all_pool_orders'])) for s,q in d.items()])
    print('strict vs tied',[(v['strict_team'],v['midrank_team']) for v in d.values()])
    for s,q in d.items():
        diff=max(q['top_pairs'],key=lambda p:p['gap'])
        print(s,diff)
if __name__=='__main__':main()
