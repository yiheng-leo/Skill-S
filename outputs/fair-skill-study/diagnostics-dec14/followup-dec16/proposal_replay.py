"""Reconstruct each candidate from its observed inputs and saved response. Never send prompts."""
import sys,json
from pathlib import Path
from collections import Counter
from statistics import fmean
from unittest.mock import patch
import trial as t,proposal as prop,scoring
from trial import c,env,st,read,home
def replay(s,name):
    hist=t.state(s,name)
    members=hist['members'][:18]
    assert len(members)==18 and members[0]['skill']==c.S0
    h=prop.Env(s,name) if name in t.VAR else c.x.Env('set',s,'simple',36,3,0)
    expected={'requests/'+h.key+'/'+x['proposal_tag']+'.json'for x in members[1:]}
    origin={key:where for where,key in scoring.receipts(s)if key in expected}
    assert len(origin)==17,(s,name,len(origin))
    finished=hist['rounds'][5]['ids']
    rows=[];seen={c.S0};old=[]
    for g in range(6):
        for i in range(g*3,(g+1)*3):
            m=members[i]
            if not i:continue
            allowed=members[:i]
            tag=f'set/{s}/{i:02d}'
            proposal_tag=tag+'/propose'
            assert m['proposal_tag']==proposal_tag
            key='requests/'+h.key+'/'+proposal_tag+'.json'
            raw=read(origin[key]/key)
            sig=raw['request']
            completion=raw['completion']
            result=completion['choices'][0]
            contents=(result['message'].get('content')or'').strip()
            def offline(path,body,num,system,temp,lim,**kwargs):
                assert 'requests/'+path+'.json'==key and num==sig['seed']
                assert sig['temperature']==temp and sig['max_tokens']==lim and sig['model']==env.MODEL
                assert sig['messages']==[dict(role='system',content=system),dict(role='user',content=body)]
                return contents
            call=prop.candidate if name in t.VAR else st._candidate
            with patch.object(c.inner,'call',offline)as unused,patch.object(c.x,'call',offline):
                op,parents,skill=call(h,tag,s,c.S0,i,old,allowed)
            assert [op,parents,skill]==[m['operator'],m['parents'],m['skill']]
            parents_text={v['skill']for v in allowed if v['id']in parents}
            assert (skill in seen)==bool(m['duplicate_of'])
            fallback=int(bool(contents)and name in t.VAR and contents!=skill)
            rows.append(dict(seed=s,method=name,id=m['id'],generation=g,operator=op,
               prior_document=int(skill in seen),same_as_parent=int(skill in parents_text),
               empty=int(not contents),limit=int(result['finish_reason']=='length'),
               output_differs=fallback,chars=len(skill),words=len(skill.split()),
               accepted=int(m['id']in hist['rounds'][g]['ids']),retained=int(m['id'] in finished),
               eval_failures=sum(x==-100 for v in m['observations']for x in v),
               input_tokens=completion['usage']['prompt_tokens'],output_tokens=completion['usage']['completion_tokens']))
            seen.add(skill)
        regenerated=st._snapshot(g,old,members[g*3:g*3+3])
        assert all(regenerated[k]==hist['rounds'][g][k] for k in ['ids','texts','design','selection','invalid','merit'])
        old=[members[int(k[1:])-1]for k in regenerated['ids']]
    assert len(rows)==17
    return rows
def main(stage):
    assert stage in ('partial','dev','confirm')
    seeds=t.CONF if stage=='confirm'else t.DEV
    out=[]
    with patch.object(env.evaluation,'TASKS',t.interface(stage=='confirm')):
        for s in seeds:
            methods=['set',t.plan(s)[-1]]if stage=='confirm'else ['set',*t.VAR]
            for name in methods:
                if stage=='partial'and not (home(s)/'exports'/(name+'.json')).exists():continue
                out+=replay(s,name)
    summary=[]
    for name in dict.fromkeys(r['method']for r in out):
        for op in ('all','LS','CS','LR','SYN'):
            data=[r for r in out if r['method']==name and (op=='all'or r['operator']==op)]
            if not data:continue
            fields=('prior_document','same_as_parent','empty','limit','output_differs','accepted','retained','eval_failures','input_tokens','output_tokens')
            row=dict(method=name,operator=op,n=len(data),**{k:sum(r[k]for r in data)for k in fields},
              retained_limit=sum(r['limit']*r['retained']for r in data),
              mean_words=fmean(r['words']for r in data))
            if op=='all':print(name,len(data),'copied',row['same_as_parent'],'capped',row['limit'],'kept capped',row['retained_limit'])
            summary.append(row)
    if stage!='partial':
        assert len(out)==204
        scoring.out(stage+'_proposals',out)
        scoring.out(stage+'_proposal_summary',summary)
if __name__=='__main__':main(sys.argv[1])

