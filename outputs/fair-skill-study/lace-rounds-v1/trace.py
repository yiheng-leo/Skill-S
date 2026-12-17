"""Secondary explanation. Reconstruct the same-round no-proposal control without any new generations."""
from analyze_rounds import DIR,names,read,digest,avg
from verify_offline import training_scores,team_merit
from itertools import combinations
import json
def details(h):
    members={m['id']:m for m in h['members']}
    scores={i:training_scores(m) for i,m in members.items()}
    def key(t):
        bad,m=team_merit(t,members,scores)
        return (-bad,m,avg(members[i]['individual'] for i in t))
    def dedup(ids):
        found={}
        for i in ids:found.setdefault(members[i]['skill'],i)
        return list(found.values())
    def selection(t):
        return avg(map(max,zip(*(members[i]['selection'] for i in t))))
    def baseline(t):
        return [max(scores[i][j][0] for i in t) for j in range(120)]
    out=[]
    for g in range(1,6):
        prior=h['rounds'][g-1]['ids']; chosen=h['rounds'][g]['ids']
        fresh=[m['id'] for m in h['members'][g*3:g*3+3]]
        pool=prior+fresh
        for mid in fresh:
            v=members[mid]
            kept=mid in chosen
            without=max(combinations(dedup([i for i in pool if i!=mid]),3),key=key) if kept else chosen
            # For rejected proposals a literal deletion leaves the exact winning tuple.
            # Admitted ones only support a local deletion test. Do not splice later history.
            def strict(j):return scores[mid][j][0]>max(scores[z][j][1] for z in prior)+1e-8
            def novel(j):return scores[mid][j]!=() and all(any(abs(a-b)>1.e-8 for a,b in zip(scores[mid][j],scores[t][j])) for t in prior)
            out.append(dict(g=g,op=v['operator'],id=mid,in_round=kept,final=mid in h['rounds'][-1]['ids'],
                    changed=v['skill'] not in [members[t]['skill'] for t in prior],
                    any_error=any(a< -99.99999 for a,b in scores[mid][:84]),
                    strict=[sum(strict(j) for j in range(k,120,3)) for k in range(3)],
                    novel_cases=sum(novel(j) for j in range(120)),without=list(without),
                    merit_delta=key(chosen)[1]-key(without)[1],selection_delta=selection(chosen)-selection(without)))
    return out
def main():
    p=read('frozen.json');test=read('results.json');data={};sums={}
    for method in names[2:]:
        data[method]={}
        for s,q in p['teams'].items():
            h=read(f'history/{s}/{method}/g5.json')
            z=details(h)
            final=q['texts'][method];orig=q['texts']['original']
            data[method][s]=dict(steps=z,final_same_as_original=set(final)==set(orig),shared_members=len(set(final)&set(orig)),
                exact_omit_LR=not any(t['op']=='LR' and t['in_round'] for t in z),
                exact_omit_SYN=not any(t['op']=='SYN' and t['in_round'] for t in z),
                actual_difference=test['by_seed'][s][method]['U']-test['by_seed'][s]['original']['U'])
        sums[method]={}
        for op in ('LR','SYN','LS','CS'):
            rows=[r for d in data[method].values() for r in d['steps'] if r['op']==op]
            if not rows:continue
            sums[method][op]=dict(slots=len(rows),changed=sum(q['changed'] for q in rows),admissions=sum(q['in_round'] for q in rows),
                at_end=sum(q['final'] for q in rows),any_error=sum(q['any_error'] for q in rows),
                strict_wins=[sum(q['strict'][j] for q in rows) for j in range(3)],no_strict_win=sum(sum(q['strict'])==0 for q in rows))
        print(method,'same',sum(d['final_same_as_original'] for d in data[method].values()),'of 6')
        for op,v in sums[method].items():
            if op in ['LR','SYN']:print(op,v)
    (DIR/'trace.json').write_text(json.dumps(dict(by_method=data,summary=sums),indent=1))
if __name__=='__main__':main()
