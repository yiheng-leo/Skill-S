"""Secondary control: both optimizers may select three texts from all evaluated proposals."""
from statistics import mean
from itertools import combinations
from readout import ROOT,SEEDS,load,save,pick,read_one
def docs(method,seed):
    if method=='Skill-S':
        return load(ROOT/'skills'/f'{seed}-sequential.json')['candidates']
    hist=load(ROOT/'opt'/f'seed-{seed}'/'history.json')
    return [item['candidate_result'] for item in hist if item.get('candidate_result')]
def freeze_archive():
    both={}
    for method in ('Skill-S','SkillOpt'):
        both[method]={}
        for s in SEEDS:
            candidates=docs(method,s)
            pool=[];seen=set()
            for r in candidates:
                if r['skill'] not in seen:pool.append({k:r[k] for k in ('skill','design','selection','sources')});seen.add(r['skill'])
            # Up to 21 choose 3 = 1330 teams; exact enumeration for both.
            best=max(combinations(pool,3),key=pick)
            both[method][str(s)]={'docs':best,'evaluated_unique_texts':len(pool),'selection':pick(best)}
    save(ROOT/'archive-freeze.json',both)
def run():
    freeze_archive()
    for method,bank in load(ROOT/'archive-freeze.json').items():
        for s,group in bank.items():
            read_one((method+'-archive',s,group['docs']))
if __name__=='__main__':run()
