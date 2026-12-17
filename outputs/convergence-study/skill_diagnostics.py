"""Summarize training dynamics and candidate roles using selection instances only."""
from collections import Counter
import json
from statistics import fmean
from train import ROOT, SIZE, envelope, save

def summarize(path):
    state=json.loads(path.read_text())
    data=state['candidates']
    members={m['id']:m for m in data}
    counts=Counter(m['operator'] for m in data)
    complete=[r for r in state['history'] if r['slot']==SIZE-1]
    entered=Counter()
    rounds=[]
    for h in complete:
        g=h['generation']
        current=[members[k] for k in h['retained']]
        new=[m for m in current if m['generation']==g]
        entered.update(m['operator'] for m in new)
        scores=envelope(current)
        # Top three from all proposals evaluated up to this budget; selected solely on individual averages.
        individual=sorted(data[:h['evaluations']],key=lambda m:fmean(m['selection']),reverse=True)[:SIZE]
        rounds.append(dict(
            g=g, retained=h['retained'], newly_retained=[m['id'] for m in new],
            selected=fmean(scores), selected_single=max(fmean(m['selection']) for m in current),
            top_three=[m['id'] for m in individual], top_three_oracle=fmean(envelope(individual)),
            family_score=[fmean(scores[i::3]) for i in range(3)]))
    change=[]
    for before,after in zip(complete,complete[1:]):
        prior=envelope([members[k] for k in before['retained']])
        now=[members[k] for k in after['retained']]
        current=envelope(now)
        delta=[x-y for x,y in zip(current,prior,strict=True)]
        largest=max(range(len(delta)),key=delta.__getitem__)
        winner=max(now,key=lambda m:m['selection'][largest])
        change.append(dict(generation=after['generation'],won=sum(d>1e-8 for d in delta),lost=sum(d<-1e-8 for d in delta),
            avg=fmean(delta),largest_gain=delta[largest],case_index=largest,winner=winner['id']))
    inner=Counter()
    for member in data:
        record=json.loads((ROOT/'records'/(member['eval_tag']+'.json')).read_text())
        for family,trials in record['trials'].items():
            if len(trials)!=2:continue
            a,b=trials
            inner['total']+=1
            inner['same_design_vector']+=a['design']==b['design']
            inner['second_draft_kept']+=record['selected'][family]==2
            inner['identical_code']+=a['source']==b['source']
    return dict(seed=state['seed'],mode=state['mode'],variant=state.get('variant','standard'),proposals=counts,entered=entered,rounds=rounds,inner=inner,changes=change)

if __name__=='__main__':
    results=[summarize(path) for path in sorted((ROOT/'skills').glob('*.json')) if path.stem.split('-')[0].isdigit()]
    save(ROOT/'skill-diagnostics.json',results)
    for r in results:
        print(r['seed'],r['mode'],r['variant'],r['entered'],[(x['g'],round(x['selected'],2)) for x in r['rounds']])
