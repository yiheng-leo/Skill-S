"""Worked example chosen for the fact that the three stored texts are identical.
Representative maps use each slot's largest unique margin. All 12 are exported.
"""
import tables_abc as t
import core as c, selection, candidates,metrics_abc as m
import numpy as np
def run():
    state=candidates.data(91601,'set')
    trio=selection.upto(state,3)
    assert len({v['skill']for v in trio})==1 and trio[0]['skill']==c.S0
    ids=[r['id']for r in c.env.CASES['selection'][1::3]]
    docs=[];scores=[]
    for mem in trio:
        row=[]
        for j,key in enumerate(mem['cache_tags']):
            rec=c.read(c.cached(91601,key))
            assert rec['skill']==c.S0
            assert rec['selection']==mem['observations'][j][84:]
            row.append(rec['selection'][1::3]);docs.append(rec['sources']['cvrp'])
        scores.append(row)
    assert len(set(docs))==6
    x=np.asarray(scores)
    assert x.shape==(3,2,12)and x.min()>-100
    y=x.mean(axis=1)
    margins=y-np.stack([np.delete(y,i,axis=0).max(0)for i in range(3)])
    fixed=int(y.mean(1).argmax())
    show=margins.argmax(1)
    assert len(set(show))==3 and min(margins[np.arange(3),show])>0
    rows=[]
    for i,key in enumerate(ids):
        rec=dict(case=key)
        for j in range(3):
            rec.update({f'slot{j+1}_repeat{v+1}':x[j,v,i]for v in range(2)})
            rec[f'slot{j+1}']=y[j,i]
        rec.update(winner=1+int(y[:,i].argmax())if margins[:,i].max()>1e-9 else 0,
             display=int(i in show),best=y[:,i].max(),fixed_slot=fixed+1,fixed_value=y[fixed,i],gain=y[:,i].max()-y[fixed,i])
        rows.append(rec)
    t.save('same_text_case',rows)
    print('Identical text',c.env.digest(c.S0)[:16],len(set(docs)),'distinct programs')
    print('Mean slot scores',y.mean(axis=1),'Set Fixed Gain', *(np.mean([r[k]for r in rows])for k in ['best','fixed_value','gain']))
    print('Example rows', [ids[i]for i in show])
if __name__=='__main__':run()
