"""Offline reproduction of proposal, implementation and survival decisions. No model calls."""
import json
from pathlib import Path
from unittest.mock import patch
from collections import Counter
from statistics import fmean
import argparse,sys
import free_study as free
import neutral_train as typed
import paired_train as alg
import fair_shared as shared
from skills_train import write_json
from assess import read,ROOT,digest

def audit(method,seed):
    path=ROOT/method/f'seed-{seed}'
    state=read(path/'state.json')
    raw=state['members']
    is_free=method=='free'
    arm={'free':'fair-free','neutral-skills':'fair-neutral-skills','paired':'fair-paired'}[method]
    initial=shared.STARTERS if method=='paired' else typed.initial()
    common='fair-common' if method=='paired' else 'fair-neutral-common'
    assert [m['skill'] for m in raw[:3]]==initial[:len(raw)]
    rows=[]; all_members=[]; team=[]; links={};counts=Counter()
    for i,m in enumerate(raw):
        gen,slot=divmod(i,3)
        mid=f's{i+1:02d}'
        assert m['id']==mid
        tag=f'{arm}/{seed}/{mid}'
        if not slot:old=list(team)
        if not gen:
            op,parents,skill='initial',[],initial[i]
        else:
            def cached(name,prompt,system,**kwargs):
                assert name==tag+'/propose'
                rec=read(ROOT/'calls'/(name+'.json'))
                payload=rec['request']
                assert payload['messages']==[{'role':'system','content':system},{'role':'user','content':prompt}]
                assert all(payload[k]==v for k,v in kwargs.items())
                val=shared.strip_fence(rec['completion']['choices'][0]['message']['content'] or '')
                if method=='neutral-skills' and not typed.parse(val):counts['parser_rejections']+=1
                if not val.strip():counts['empty']+=1
                return val
            author={'paired':alg.propose,'neutral-skills':typed.propose,'free':free.author}[method]
            with patch.object(shared,'llm',cached):
                op,parents,skill=author(shared,tag,gen,slot,old)
        assert (op,parents,skill)==(m['operator'],m['parents'],m['skill'])
        tags=[tag+'/a' if gen else f'{common}/{seed}/initial/{i}',tag+'/b']
        assert tags==m['tags']
        if is_free and not gen:tags[1]=tags[1].replace('fair-free/','fair-neutral-skills/')
        results=[]
        for key in tags:
            r=read(ROOT/'records'/(key+'.json'))
            assert r['tag']==key and r['skill']==skill and r['signature']==shared.digest([key,skill,'sequential'])
            for f in alg.FAMILIES:
                for k,t in enumerate(r['trials'][f],1):
                    response=read(ROOT/'calls'/key/'inner'/f/(str(k)+'.json'))
                    assert ('Fixed skill:\n'+skill) in response['request']['messages'][-1]['content']
                    assert t['source']==shared.strip_fence(response['completion']['choices'][0]['message'].get('content') or '')
            results.append(r)
        rec=alg.member(shared,results,m['tags'],mid,skill,op,parents)
        assert m==rec
        if any(x['skill']==skill for x in all_members):counts['duplicates']+=1
        all_members.append(m)
        team=list(alg.choose(old+all_members[gen*3:]))
        snap=state['history'][2*i+1]
        assert snap['retained']==[x['id'] for x in team] and abs(alg.merit(team)-snap['merit'])<1e-8
        if slot==2:assert state['rounds'][gen]==snap
        counts[op]+=1
        rows.append(dict(id=mid,operator=op,parents=parents,text_sha=digest(skill),calls=tags,
                     retained=snap['retained'],selection=snap['selection_mean'],objective=snap['merit']))
    done=(path/'final.json').exists()
    if done:
        assert len(rows)==18 and read(path/'final.json')['docs']==team
    return dict(complete=done,counts=counts,steps=rows,current=[x['id'] for x in team],
                evolved_final=sum(x['skill'] not in initial for x in team))
if __name__=='__main__':
    data={}
    for method in ['neutral-skills','free','paired']:
        data[method]={}
        for path in sorted((ROOT/method).glob('seed-*/state.json')):
            seed=int(path.parent.name.split('-')[1])
            q=audit(method,seed)
            print(method,seed,len(q['steps']),q['current'],dict(q['counts']))
            data[method][seed]=q
    if all(len(d)==6 and all(v['complete'] for v in d.values()) for d in data.values()):
        write_json(ROOT/'neutral-study'/'verified-evolution.json',data)
