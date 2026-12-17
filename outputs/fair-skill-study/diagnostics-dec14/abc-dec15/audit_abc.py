"""Rebuild request seeds and draft decisions using cached responses. No NLP output is executed.
Checks training and test independently. Run after every planned block is complete.
"""
from pathlib import Path
import sys,os,time,statistics,hashlib
from collections import Counter
import core as c
from core import env,read,base,OLD,HERE,x
import ledger as led,selection,readout,candidates
import numpy as np
from functools import lru_cache
def total(ledger,q):
    p=OLD/q[0]/q[1]
    obj=read(p)
    r=ledger.ledger[q]
    v=obj['completion']
    assert obj['request']['model']==env.MODEL==v['model'],(p,v['model'])
    assert r['input_tokens']==v['usage']['prompt_tokens'] and r['output_tokens']==v['usage']['completion_tokens']
    assert r['input_tokens']+r['output_tokens']==v['usage']['total_tokens']
    return obj['request'],v
@lru_cache(300)
def score_lookup(src,which,f):
    i=c.inner.F.index(f)
    cases=env.CASES[which][i::3]
    key=env.digest([src,which,f,cases])
    t=read(env.ROOT/'scores'/(key+'.json'))
    assert len(t['scores'])==len(cases)
    for cost,ref,score in zip(t['raw'],env.REFS[which][i::3],t['scores'],strict=True):
        truth=100*(ref/cost['cost']-1)if 'cost'in cost else -100
        assert abs(truth-score)<1e-10
    return t['scores']
def impl(s,tag,book,counts):
    pos=0
    rec=read(c.cached(s,tag))
    role=tag.split('/')[1];idx=int(tag.split('/')[3])
    assert role in ('train','abc_readout') and len(rec['design'])==84 and len(rec['selection'])==36
    keys=book.impl(s,tag)
    for j,f in enumerate(c.inner.F):
        trials=rec['trials'][f]
        assert len(trials)==2
        for n,trial in enumerate(trials,1):
            key=keys[pos];pos+=1
            req,completion=total(book,key)
            expected=x.evalseed(s,role,idx,f,n)
            msg=c.inner.prompt(rec['skill'],f,None if n==1 else trials[0])
            assert req['messages']==[dict(role='system',content='Write a deterministic compact Python heuristic.'),
                                     dict(role='user',content=msg)]
            assert req['seed']==expected and req['temperature']==.7 and req['max_tokens']==2200
            source=env.strip_fence((completion['choices'][0]['message'].get('content')or '').strip())
            assert source==trial['source'] and n==trial['iteration']
            assert score_lookup(source,'design',f)==trial['design']
            counts['validated_drafts']+=1
            counts['length_limited_drafts']+=int(completion['choices'][0].get('finish_reason')=='length')
        winner=max(trials,key=c.inner.key)
        counts['draft_'+str(winner['iteration'])]+=1
        assert rec['selected'][f]==winner['iteration'] and rec['design'][j::3]==winner['design']
        src=winner['source']if any(v>-100 for v in winner['design']) else ''
        assert rec['sources'][f]==src and score_lookup(src,'selection',f)==rec['selection'][j::3]
    counts['verified_'+role]+=1
def gate(s,b,counts):
    for j,hist in enumerate(selection.opt_history(s,b)):
        baseline=read(c.optpath(s,b,j)/'protocol.json')
        assert baseline['revision']==c.opt.pinned.REVISION and baseline['epochs']==b//9
        prior=hist[0]
        assert prior['skill']==c.S0
        assert len(hist)==b//3
        for row in hist[1:]:
            counts['gate_checked']+=1
            accept=row['action'].startswith('accept')
            if row['proposed_tag']:
                rec=read(c.cached(s,row['proposed_tag']))
                lead=statistics.fmean(rec['selection'])-statistics.fmean(prior['selection'])
                if abs(lead)>1e-7:
                    assert accept==(lead>0),(s,b,j,row['stage'],lead,row['action'])
                else:counts['near_ties']+=1
                counts['reused_slots']+=int(row['reused'])
                if accept:
                    counts['accepted']+=1
                    assert rec['selection']==row['selection'] and rec['skill']==row['skill']
            else:
                assert not accept
                counts['skipped']+=1
            if not accept:
                assert row['selection']==prior['selection'] and row['skill']==prior['skill']
            prior=row
        assert prior['skill']==read(c.optpath(s,b,j)/'final.json')['skill']
def train_selector(s,k,b,counts):
    ds=candidates.data(s,k)
    ids=[]
    for g in range(b//6):
        prior=[ds['members'][int(mid[1:])-1] for mid in ids]
        cut=ds['members'][g*3:g*3+3]
        orig=ds['rounds'][g]
        assert orig['generation']==g
        calc=candidates.retain(prior,cut,g,k=='wide')
        assert all(calc[t]==orig[t] for t in ('texts','ids','selection','merit','design','invalid','filler_ids','distinct_count'))
        if 'population'in orig:assert calc['population']==orig['population']
        ids=calc['population']
        for m in cut:
            for i,tag in enumerate(m['cache_tags']):
                rec=read(c.cached(s,tag))
                assert rec['skill']==m['skill'] and m['observations'][i]==rec['design']+rec['selection']
        if k=='random':
            assert all(m['parents']==['s01'] and m['operator']=='independent'for m in cut if m['slot'])
        counts['survival_checks']+=1
    assert ds['members'][0]['skill']==c.S0
def audit(final=False):
    c.verify()
    book=led.Book()
    book.verify_archive()
    counts=Counter();refs=set();tags=set()
    for s in c.SEEDS:
        for arm in led.OPTS:
            done=[b for b in c.BUDGETS if (base(s)/'exports'/f'{arm}-{b}.json').exists() or (s in c.OLD_SEEDS and b<=72 and arm in ('opt','set'))]
            if final:assert len(done)==3
            if not done:continue
            if arm!='opt':train_selector(s,arm,max(done),counts)
            for b in done:
                if arm=='opt':gate(s,b,counts)
                charges,keys=book.training(s,arm,b)
                refs|=charges;tags|={(s,v)for v in keys}
        for b in c.BUDGETS:
            if not(base(s)/'test'/f'b{b}.json').exists():
                assert not final
                continue
            plan,keys,bank=readout.retrieve(s,b)
            assert plan==selection.selections(s,b)
            all_t={t for slot in keys.values()for draws in slot for t in draws}
            assert all_t==set(bank)
            for t in all_t:
                refs.update(book.impl(s,t));tags.add((s,t))
    for s,tag in sorted(tags):impl(s,tag,book,counts)
    for key in sorted(refs):
        if book.ledger[key]['kind']=='operator':
            req,resp=total(book,key)
            assert not any(panel in json for panel in c.PANELS for json in [str(req['messages'])])
            counts['verified_optimizer']+=1
            counts['length_limited_optimizer']+=int(resp['choices'][0].get('finish_reason')=='length')
    assert counts['validated_drafts']+counts['verified_optimizer']==len(refs)
    new={q for q in book.ledger if q[0]!='.'}
    if final:assert new<=refs
    print('Verified',len(refs),'request records,',len(new-refs),'still outside completed blocks.',flush=True)
    print(dict(counts),flush=True)
    if final:c.write(HERE/'tables'/'audit.json',dict(counts,verified_receipts=len(refs),new_receipts=len(new)))
if __name__=='__main__':audit('--final' in sys.argv)
