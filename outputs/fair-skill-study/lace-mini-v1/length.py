"""Secondary check specified after 4 DI overflows, before looking at any LACE panel outcomes.
Only the word-count gate changes, 270 -> 400. No re-prompting or manual rewriting.
Apply uniformly to each of 30 existing proposals, and evaluate only changed records.
Spend only remaining room within 324 extra calls. If insufficient, skip en bloc.
"""
from select_teams import *
from evaluate import Server
from assess import score_draw
import re
NS='lace-limit-v1'
def parse(raw,doc,limit):
    try:
        obj=json.loads(raw[raw.index('{'):raw.rindex('}')+1]);edits=obj['changes']
        if not isinstance(edits,list) or not 1<=len(edits)<=3 or not isinstance(obj['reason'],str):return doc,'format'
        lines=doc.splitlines();stop=len(lines)+1;words=0
        for e in sorted(edits,key=lambda v:v['start'],reverse=True):
            a,b,v=e['start'],e['end'],e['text']
            if type(a)!=int or type(b)!=int or not 1<=a<=b<stop:return doc,'range'
            if type(v)!=str or not v.strip() or re.search(r'\b(?:TSP|CVRP|BP|Skill-S|SkillOpt)\b|^#',v,re.I):return doc,'content'
            stop=a;words+=len(v.split());lines[a-1:b]=v.splitlines()
        text='\n'.join(lines)
        if words>limit:return doc,'words_'+str(words)
        if not 350<=len(text)<=4400:return doc,'size'
        return text,('same' if text==doc else 'ok')
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):return doc,'json'
def model(tag,*args,**kwargs):
    disk()
    pre,s,op,rest=tag.split('/',3)
    assert pre==NS and op in OPS and 'seed' not in kwargs
    req=read(ROOT/'calls'/NAME/s/op/(rest+'.json'))['request']
    assert req['model']==env.MODEL
    return base.raw(tag,*args,seed=req['seed'],**kwargs)
def setup():
    lock_json(OUT/'limit-plan.json',dict(code=sha(__file__),limit=400,compare='all word-limit rejections only, same raw output, 2 x 2 training, one-slot swap, frozen code test only; no other changes. Conditional all-or-none if 12*changes + planned independent readouts <= 324.'))
def run():
    setup()
    if sys.argv[1]=='lock':return
    assert sys.argv[1]=='run'
    info={};changed={}
    for s,o in order():
        tag=f'{NAME}/{s}/{o}/propose'
        c=read(ROOT/'calls'/(tag+'.json'))['completion']['choices'][0]['message']['content']
        raw=env.strip_fence(c or '')
        p=inputs(s,o)[0]
        orig,why=parse(raw,p,270)
        more,why2=parse(raw,p,400)
        assert orig==mechanism.parse(raw,p)==trials(s)[o]['skill']
        info[f'{s}-{o}']=dict(reason=why,relaxed=why2)
        if more!=orig:
            assert why.startswith('words_')
            changed[s,o]=more
    frozen=read(OUT/'frozen.json')
    allowed=12*len(changed)+frozen['calls']<=324
    print('rejections with unchanged original suggestions eligible after relaxing',len(changed),'within cap',allowed,flush=True)
    newdata={}
    if allowed:
        with patch.object(env,'llm',model):
            for (s,o),text in changed.items():
                tags=[f'{NS}/{s}/{o}/'+k for k in ('a','b')]
                rows=[]
                for t in tags:
                    health();rows.append(env.evaluate(t,text))
                c=alg.member(env,rows,tags,o,text,o,trials(s)[o]['parents'])
                old,m=base.start(s)
                team=prior.choose(old+m[-3:-1]+[c])
                ids=[v['id'] for v in team]
                d=dict(ids=ids,retained=o in ids,individual=c['individual'],text=text,tags=tags,invalid=int((prior.data([c])[:,:,:84]==-100).sum()))
                print(s,o,ids,d['invalid'],flush=True)
                newdata[f'{s}-{o}']=d
    for k,d in newdata.items():
        s,o=k.split('-');orig=frozen['teams'][s]
        def score(t):
            z=read(ROOT/'records'/(t+'.json'))
            return np.asarray(score_draw(z['sources'],panels()['cases'],Server,output=OUT)[0])
        def value(team,revised):
            return float(np.stack([np.mean([score(t) for t in (d['tags'] if revised and x==o else orig['train'][x])],axis=0) for x in team]).max(0).mean())
        d['before']=value(orig['arms']['swap_'+o],False)
        d['after']=value(d['ids'],True)
        d['standalone']=value([o],True)
    ledger=[json.loads(l) for l in (ROOT/'usage.jsonl').read_text().splitlines() if '"calls/'+NS+'/' in l]
    assert len(ledger)==12*len(newdata) and len(ledger)+frozen['calls']<=324
    lock_json(OUT/'limit-results.json',dict(audit=info,allowed=allowed,changes=newdata,calls=len(ledger),tokens=sum(t['input_tokens']+t['output_tokens'] for t in ledger)))
if __name__=='__main__':
    with (OUT/'limit.lock').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_NB|fcntl.LOCK_EX)
        run()
