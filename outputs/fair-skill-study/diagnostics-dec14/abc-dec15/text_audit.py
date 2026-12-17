"""Secondary audit of text diversity, parser fallbacks, and an alternative treatment of duplicate exports.
No rewrites or retries of returned text. The production parser is the invariant.
"""
import tables_abc as tb,core as c,selection,candidates,ledger
from core import base,env,read
from collections import Counter
from statistics import fmean
import json,re,numpy as np
import metrics_abc as met
def why(raw,doc):
    try:
        obj=json.loads(raw[raw.index('{'):raw.rindex('}')+1]);edits=obj['changes']
        if not isinstance(edits,list) or not 1<=len(edits)<=3 or not isinstance(obj['reason'],str):return 'response_schema'
        lines=doc.splitlines();stop=len(lines)+1;words=0
        for e in sorted(edits,key=lambda v:v['start'],reverse=True):
            a,b,v=e['start'],e['end'],e['text']
            if type(a)!=int or type(b)!=int or not 1<=a<=b<stop:return 'line_range'
            if type(v)!=str or not v.strip():return 'empty_edit'
            if re.search(r'\b(?:TSP|CVRP|BP|Skill-S|SkillOpt)\b|^#',v,re.I):return 'name_or_heading'
            stop=a;words+=len(v.split());lines[a-1:b]=v.splitlines()
        text='\n'.join(lines)
        if words>270:return 'word_limit'
        if not 350<=len(text)<=4400:return 'length'
        if text==doc:return 'no_change'
        return 'changed'
    except (json.JSONDecodeError,ValueError):return 'invalid_json'
    except (TypeError,KeyError,AttributeError,IndexError):return 'response_schema'
def inspect(s,k,members):
    prev=set()
    for i,v in enumerate(members):
        text=v['skill']
        status='starter';parent=None;finish='';pid=''
        if i:
            folder,tag=v.get('request',('.',candidates.ordinary(s).key+'/'+v['proposal_tag']))
            z=read(c.OLD/folder/'requests'/(tag+'.json'))
            user=z['request']['messages'][-1]['content']
            m=re.search(r'Designated parent (s\d+) to modify:\n',user)
            pid=m.group(1)if m else v['parents'][0]
            parent=members[int(pid[1:])-1]['skill']
            assert c.st._number(parent)in user
            answer=z['completion']['choices'][0]
            raw=(answer['message'].get('content')or'').strip()
            finish=answer.get('finish_reason','')
            status=why(raw,parent)
            assert c.st.mechanism.parse(raw,parent)==text,(s,k,v['id'],pid)
            assert (text!=parent)==(status=='changed')
            if k=='random':
                assert pid=='s01' and 'Starting text to edit:\n'+c.st._number(c.S0)in user
                assert 'Lowest conservative design'not in user and 'Parent results'not in user
        else:assert text==c.S0
        yield dict(seed=s,method=k,member=v['id'],slot=i+1,op=v['operator'],generation=i//3,
                   actual_parent=pid,diagnosis=status,finish=finish,new_text=int(text not in prev),
                   kept_parent=int(bool(i)and text==parent),chars=len(text),text_id=env.digest(text)[:24])
        prev.add(text)
def grouped(data,texts):
    keep=[]
    for doc in dict.fromkeys(texts):
        keep.append(data[[j for j,t in enumerate(texts)if t==doc]].mean(0))
    z=np.stack(keep)
    a=float(z.max(0).mean())
    b=float(z.mean(axis=-1).max(axis=0).mean())
    return dict(unique=len(keep),set=a,fixed=b,gain=a-b)
def run():
    book=ledger.Book()
    edits=[];steps=[];ends=[];snap=[]
    for s,k,b in tb.frozen.jobs():
        if k!='opt':
            state=candidates.data(s,k)
            items=list(inspect(s,k,state['members'][:b//2]))
            edits.extend(items)
            for cap in c.BUDGETS:
                if cap>b:continue
                z=items[:cap//2];reasons=Counter(x['diagnosis']for x in z)
                snap.append(dict(seed=s,method=k,budget=cap,n=len(z),different=sum(x['new_text']for x in z),
                  copies=sum(x['kept_parent']for x in z),truncated=sum(x['finish']=='length'for x in z),
                  **{key:reasons[key] for key in ['changed','invalid_json','name_or_heading','line_range',
                       'length','word_limit','response_schema','empty_edit','no_change']}))
        for row in book.stream(s,k,b):
            obj=[[tb.load(s,t)for t in g]for g in row['retained']]
            docs=[z[0]['skill']for z in obj]
            val=met.grouped([[r['selection']for r in z]for z in obj]).mean(1)
            active=met.macro(val)
            group=grouped(val,docs)
            snapscore=state['rounds'][row['budget']//6-1]['selection']if k!='opt'else ''
            steps.append(dict(seed=s,method=k,horizon=b,budget=row['budget'],**active,
                          **tb.pre(group,'merged_'),unique_core_training_log=snapscore))
    for b,seeds in tb.ready().items():
        for s in seeds:
            plan,refs,bank=tb.readout.retrieve(s,b)
            for k in refs:
                x=np.array([[bank[tag]['scores']for tag in g]for g in refs[k]]).mean(1).reshape(3,3,40)
                reg=met.macro(x)
                collapsed=grouped(x,plan['docs'][k])
                assert collapsed['set']<=reg['set']+1e-9
                if k in ['start','same']:assert abs(collapsed['gain'])<1e-9
                ends.append(dict(seed=s,method=k,budget=b,**reg,**tb.pre(collapsed,'merged_')))
    tb.save('proposal_edits',edits);tb.save('proposal_summary',snap)
    tb.save('duplicate_checkpoints',steps);tb.save('duplicate_readout',ends)
    for k in ('set','wide','random'):
        for b in (36,72,144):
            v=[z for z in snap if z['method']==k and z['budget']==b]
            if not v:continue
            print(k,b,'seeds',len(v),{m:sum(x[m]for x in v)for m in ['n','different','copies','truncated','invalid_json','name_or_heading','word_limit','line_range']})
if __name__=='__main__':run()
