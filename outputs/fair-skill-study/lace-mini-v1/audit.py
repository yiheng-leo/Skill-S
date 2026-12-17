"""Offline integrity checks for supplementary comparisons. No credentials or model calls needed."""
from verify import *
def main():
    p=load(ROOT,'slot-plan.json')
    slots=load(ROOT,'slots.json')
    assert sha(ROOT/'slot_check.py')==p['code']
    rows=load(ROOT,'scores.json')['rows']|slots['extra']
    for s,q in p['tags'].items():
        for name,tags in q.items():
            assert sorted(int(t[0].split('/')[2]) for t in tags)==[0,1,2]
            verify([[rows[x] for x in names] for names in tags],slots['both']['by_seed'][s][name])
    lim=load(ROOT,'limit-results.json')
    assert sha(ROOT/'length.py')==load(ROOT,'limit-plan.json')['code']
    assert 12*len(lim['changes'])==lim['calls']
    rep=load(ROOT,'repair-results.json')
    assert sha(ROOT/'repair.py')==load(ROOT,'repair-plan.json')['sha'] and len(rep['rows'])==20
    for k in ('ER','EI'):
        for method in ('generic','targeted'):
            v=sum(all(-100 not in row[method][s]['scores'] for s in ['design','selection']) for row in rep['rows'] if row['kind']==k)
            assert v==rep['totals'][k]['both'][method]
    costs=load(ROOT,'costs.json');old=load(mini,'costs.json')
    assert costs['readout']['calls']+lim['calls']+slots['calls']<=324
    calls=costs['total']['calls']+lim['calls']+rep['calls']+slots['calls']
    tokens=costs['total']['tokens']+lim['tokens']+rep['tokens']+slots['tokens']
    assert sha(ROOT/'verify_guard.py')==load(ROOT,'guard-transfer-plan.json')['code']
    print('LACE + sensitivity',calls,tokens,'all new calls & tokens across both pilots',calls+old['total']['requests'],tokens+old['total']['tokens'])
if __name__=='__main__':main()
