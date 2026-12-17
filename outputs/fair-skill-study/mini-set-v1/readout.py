"""Readout for the frozen 48-case pilot. No changes to previous caches."""
from choose import *
from assess import score_draw
from concurrent.futures import ThreadPoolExecutor
def get(suffix,text,origin):
    disk()
    tag=(TEMP if origin=='cached' else NAME)+'/'+suffix
    if not cache(tag).exists():
        assert origin=='new'
        env.evaluate(tag,text,mode='sequential')
    r=read(cache(tag))
    assert r['tag']==tag and r['skill']==text and r['signature']==env.digest([tag,text,'sequential'])
    for f in FAMILIES:
        for j in ('1','2'):
            c=read(ROOT/'calls'/tag/'inner'/f/(j+'.json'))
            req=c['request']
            expected=int(env.digest([TEMP,*suffix.split('/')[:3],f,j])[:7],16)
            assert req['seed']==expected and req['model']==env.MODEL and text in req['messages'][-1]['content']
            assert req['temperature']==.7 and req['max_tokens']==2200
    return r['sources']
def check_ledger(plan):
    entries=[json.loads(l) for l in (ROOT/'usage.jsonl').read_text().splitlines() if '"calls/'+NAME+'/' in l]
    found={str(p.relative_to(ROOT)) for p in (ROOT/'calls'/NAME).rglob('*.json')}
    assert len(entries)==len(found)==plan['planned_calls']<=270 and found=={v['path'] for v in entries}
    table={}
    for group in ('proposal','train','readout','total'):
        def label(v):
            return ('proposal' if v['kind']=='operator' else 'train' if '/s18/' in v['path'] else 'readout')
        batch=[v for v in entries if group=='total' or label(v)==group]
        table[group]={'requests':len(batch),'tokens':sum(v['input_tokens']+v['output_tokens'] for v in batch)}
    assert table['proposal']['requests']==6 and table['train']['requests']==72
    lock_json(OUT/'costs.json',table)
    print(table,flush=True)
def run():
    plan=freeze()
    cases=read(OUT/'panels.json')['cases']
    # Keep the input order fixed, in each family all 8 A cases then all 8 B cases.
    allcases=[v for f in FAMILIES for p in cases for v in p if v['family']==f]
    bank=tags(plan['teams']); known=plan['readouts']
    assert len(allcases)==48 and set(bank)==set(known)
    assert sum(v=='new' for v in known.values())*6+78==plan['planned_calls']
    old=[t for t in bank if known[t]=='cached'];new=[t for t in bank if known[t]=='new']
    print('Cached',len(old),'new',len(new),flush=True)
    health()
    def fill():
        with patch.object(env,'llm',model):
            for i,t in enumerate(new):
                if i%3==0:health()
                get(t,bank[t],known[t])
                print('Paired program search',i+1,'of',len(new),flush=True)
    # One serial scorer, shared CPU lock even while a new program is being evaluated.
    result={};count=0;exe=env.execute
    class Server:
        evaluation=env.evaluation
        @staticmethod
        def execute(code,items):
            nonlocal count
            disk()
            if count%18==0:health()
            count+=1
            return exe(code,items)
    with ThreadPoolExecutor(1) as ex:
        bg=ex.submit(fill)
        for i,t in enumerate(old+new):
            if i==len(old) or bg.done():bg.result()
            sources=get(t,bank[t],known[t])
            scores,errors=score_draw(sources,allcases,Server,output=OUT)
            assert len(scores)==len(allcases)
            result[t]=dict(scores=scores,failed=errors,code={f:digest(v) for f,v in sources.items()})
            if i%20==0:print('Readout bundles',i+1,'/',len(bank),flush=True)
        bg.result()
    check_ledger(plan)
    lock_json(OUT/'scores.json',dict(rows=result,locked=sha(OUT/'locked.json'),order=[v['id'] for v in allcases]))
    print('Ready for analysis.',flush=True)
if __name__=='__main__':
    with (OUT/'run.lock').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run()
