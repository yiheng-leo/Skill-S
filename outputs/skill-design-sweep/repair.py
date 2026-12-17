"""Exploratory paired second draft starting from identical observed failed first drafts."""
import hashlib
import json
import statistics as st
import pilot
from pilot import ROOT, FAMILIES, TASK, text_for, means, follows, evaluate, dump, Gateway, MODEL, strip_fence
gw=Gateway(ROOT)
rows=[]
for path in sorted((ROOT/'history').glob('inner-*.json')):
    row=json.loads(path.read_text())[0]
    if all(row['adherence']): continue
    _,concept,form,rep=path.stem.split('-')
    primary='x (immediate cost)' if concept=='local' else 'y (future risk)'
    for repeat in (1,2):
        base=f'repair-{concept}-{form}-{rep}-{repeat}'
        seed=int(hashlib.sha256(base.encode()).hexdigest()[:7],16)
        for arm in ('retry','decision-check','observed-feedback'):
            tag=base+'/'+arm
            extra='' if arm=='retry' else f' Before returning weights, test two actions with equal other features and {primary} increasing from 0.2 to 0.8. The solver selects the smaller score. The higher-cost action should receive a higher score. Check the direction across the remaining feature ranges.'
            if arm=='observed-feedback':
                evidence=[]
                for f,ok in zip(FAMILIES,row['adherence']):
                    if ok: continue
                    a,b,c,d,e=row['w'][f]
                    if concept=='local':
                        y=min((0.,1.),key=lambda y:a+d*y);z=0.
                        v1=(a+d*y)*0.2+b*y;v2=(a+d*y)*0.8+b*y
                        fixed=f'y={y}, z=0'
                    else:
                        x,z=min(((x,z) for x in (0.,1.) for z in (0.,1.)),key=lambda t:b+d*t[0]+e*t[1])
                        v1=(b+d*x+e*z)*0.2+a*x+c*z;v2=(b+d*x+e*z)*0.8+a*x+c*z
                        fixed=f'x={x}, z={z}'
                    evidence.append(f'{f}: with {fixed}, when {primary} increases from 0.2 to 0.8 your score goes from {v1:.3f} to {v2:.3f}.')
                extra=' The evaluator executed the directional check and found these failures: '+' '.join(evidence)+' The solver minimizes. Correct these failed rules: calculate a revised set of coefficients whose score increases with the primary cost while the other features remain fixed. Apply the direction across the unit cube.'
            prompt=TASK+'\nFixed skill: '+text_for(concept,form)+'\nYour previous weights and their design scores in family order: '+json.dumps([row['w'],means(row['design'])])+'. Revise them to improve performance while respecting the skill.'+extra
            payload={'model':MODEL,'messages':[{'role':'system','content':'Return only the requested response. Be concise.'},{'role':'user','content':prompt}],
                     'max_tokens':1500,'temperature':0.7,'seed':seed,'user':'paired-repair-'+str(seed)}
            res=gw.request(payload,ROOT/'calls'/(tag+'.json'),'repair-diagnostic','pilot/train')
            try:
                w=json.loads(strip_fence(res['choices'][0]['message'].get('content') or ''))
                if set(w)!=set(FAMILIES) or any(len(v)!=5 or any(type(t) not in (int,float) or not abs(t)<=100 for t in v) for v in w.values()): raise ValueError()
                passes=[follows(w[f],concept) for f in FAMILIES]
                record=dict(passed=passes,audit=st.mean(evaluate(w,'audit')))
            except (ValueError,TypeError,AttributeError):record=dict(invalid=True)
            rows.append(dict(parent=path.stem,rep=repeat,arm=arm,initial=row['adherence'],**record))
            dump(ROOT/'paired-check.json',rows)
