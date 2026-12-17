"""Transfer the earlier pilot's one selected rule, no edits after seeing the second panel.
Use the exact same programs as mini-set-v1. This checks repeatability across instances only.
"""
from evaluate import *
from statistics import fmean,stdev
from metrics import summarize,contrast,means
from itertools import product
OLD=ROOT/'mini-set-v1'
KEYS=('initial','native','final_cross','all_max','family_guard')
def setup():
    mini=read(OLD/'locked.json');chosen=read(OLD/'scores.json')
    assert chosen['locked']==sha(OLD/'locked.json')
    p=panels()
    assert not set(map(fingerprint,p['cases'])) & set(map(fingerprint,cases_in(read(OLD/'panels.json'))))
    evidence=dict(code=sha(__file__),old_lock=sha(OLD/'locked.json'),old_scores=sha(OLD/'scores.json'),
              primary='family_guard minus native. Report U, within and switching advantage across implementations on 48 new cases, and sensitivity excluding 803. No changes or new model calls. Same historical programs. Check against all_max, initial and final_cross as context.',cases=digest(p))
    lock_json(OUT/'guard-transfer-plan.json',evidence)
    return mini,chosen,p
def main():
    mini,chosen,p=setup()
    if sys.argv[1]=='lock':return
    assert sys.argv[1]=='run'
    results={};store={}
    for s in map(str,SEEDS):
        q=mini['teams'][s]['text']
        same={}
        for k in ('initial','final_cross','all_cross','final_max','all_max','backup','keep_best','family_guard','personal','guard_cs','native'):
            for j,text in enumerate(q.get(k,[])):same.setdefault(text,j)
        def evaluate_one(text,j):
            rows=[]
            for r in (1,2,3):
                suffix=f'{s}/{j}/{r}/{digest(text)[:24]}'
                tag=(TEMP if mini['readouts'][suffix]=='cached' else 'mini-set-v1')+'/'+suffix
                if tag not in store:
                    rec=record(tag,text,True)
                    codes=rec['sources']
                    assert chosen['rows'][suffix]['code']=={k:digest(v) for k,v in codes.items()}
                    scores,failed=score_draw(codes,p['cases'],Server,output=OUT)
                    store[tag]=dict(scores=scores,failed=failed)
                rows.append(store[tag])
            return rows
        for key in KEYS:
            for label,idx in [('same_slot',range(48)),('shared',range(48)),('panel_a',[i for i in range(48) if i%16<8]),('panel_b',[i for i in range(48) if i%16>=8])]:
                rows=[evaluate_one(t,same[t] if label=='shared' else j) for j,t in enumerate(q[key])]
                results.setdefault(label,{}).setdefault(s,{})[key]=summarize(rows,idx)
        print('Guard readout',s,flush=True)
    out={}
    for label,by in results.items():
        vs={k:contrast(by,'family_guard',k) for k in KEYS if k!='family_guard'}
        vals=vs['native']['seed_change'];v=list(vals.values())
        vs['excluding_803']=fmean(v[:-1])
        vs['paired_t_95_halfwidth']=2.570582*stdev(v)/(6**.5)
        vs['sign_flip_two_sided']=sum(abs(sum(a*b for a,b in zip(sign,v)))>=abs(sum(v))-1.e-9 for sign in product((-1,1),repeat=6))/64
        avg={k:means([r[k] for r in by.values()]) for k in KEYS}
        out[label]=dict(by_seed=by,contrasts=vs,means=avg)
        print(label,[(k,round(a['U'],4),round(a['within'],4)) for k,a in avg.items()],vs['native']['wins_ties_losses'],vs['excluding_803'])
    lock_json(OUT/'guard-transfer-scores.json',store)
    lock_json(OUT/'guard-transfer.json',out)
if __name__=='__main__':main()
