"""Diagnose transfer across cases and across implementations, pairing the original selection panel.
Secondary analysis only. These scores do not select the training horizon or modify any method.
"""
import tables_abc as tb
import core as c,readout,ledger,selection,replay_abc as pr,metrics_abc as met
from sensitivity_abc import one
import numpy as np
from collections import Counter
from statistics import fmean
def family_table():
    out=[];checks=[]
    ledgerbook=ledger.Book()
    for b,seeds in tb.ready().items():
        for s in seeds:
            plan,refs,bank=readout.retrieve(s,b)
            for k in ledger.OPTS:
                snapshots=ledgerbook.stream(s,k,b)
                tags=snapshots[-1]['retained']
                rec=[[tb.load(s,t)for t in slot]for slot in tags]
                docs=plan['docs'][k]
                assert all(all(r['skill']==m for r in group)for m,group in zip(docs,rec))
                orig=met.grouped([[r['selection'] for r in g]for g in rec])
                new=met.grouped([[bank[t]['selection']for t in g]for g in refs[k]])
                confirm=np.array([[bank[t]['scores']for t in g]for g in refs[k]]).reshape(3,3,3,40)
                vals={'train':orig,'fresh':new,'confirm':confirm}
                prog=[[pr.lookup(s,t)for t in g]for g in tags]
                if any(z is None for g in prog for z in g):continue
                vals['replay']=np.array([[r['scores'] for r in group]for group in prog]).reshape(3,len(tags[0]),3,40)
                for j,f in enumerate(met.F):
                    row=dict(seed=s,budget=b,method=k,problem=f)
                    for label,data in vals.items():
                        z=met.best(data.mean(1))
                        expected=one(data)
                        for v in z:
                            row[f'{label}_{v}']=z[v][j]
                            row[f'{label}_matched_{v}']=expected[v][:,j].mean()
                        row[label+'_failed_cases_per_draw']=float((data[:,:,j,:]==-100).sum(-1).mean())
                    row.update(avg_abs_change=float(abs(new.mean(1)[:,j].mean(-1)-orig.mean(1)[:,j].mean(-1)).mean()),
                               avg_slot_sd=float(new[:,:,j,:].mean(-1).std(axis=1,ddof=1).mean()),
                               one_draw_set_shift=row['fresh_matched_set']-row['train_matched_set'],
                               one_draw_gain_shift=row['fresh_matched_gain']-row['train_matched_gain'])
                    out.append(row)
                z={'seed':s,'method':k,'budget':b}
                for label,data in vals.items():
                    for metname,val in met.best(data.mean(1)).items():
                        z[label+'_'+metname]=float(val.mean())
                    for metname,val in one(data).items():
                        z[label+'_matched_'+metname]=float(val.mean())
                z['selection_same_cases_new_code']=z['fresh_matched_set']-z['train_matched_set']
                z['same_code_new_cases']=z['replay_matched_set']-z['train_matched_set']
                z['mean_chars']=fmean(map(len,docs))
                z['max_chars']=max(map(len,docs))
                z['distinct']=len(set(docs))
                z['uses_starter']=int(c.S0 in docs)
                z['held_out_selection_shift']=z['confirm_set']-z['fresh_set']
                checks.append(z)
    tb.save('transfer_by_problem',out)
    tb.save('transfer',checks)
    for b in c.BUDGETS:
        for k in ledger.OPTS:
            group=[r for r in checks if r['method']==k and r['budget']==b]
            if group:print(b,k,len(group),*(round(fmean(v[key] for v in group),3)for key in ['mean_chars','train_matched_set','fresh_matched_set','selection_same_cases_new_code','same_code_new_cases','confirm_set']))
if __name__=='__main__':family_table()
