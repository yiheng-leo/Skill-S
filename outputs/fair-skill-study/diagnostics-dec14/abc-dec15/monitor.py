"""No provider access. Read progress including partial work and Mac guard state."""
import json,sys,time,datetime as dt,shutil,hashlib
from pathlib import Path
from collections import Counter
HERE=Path(__file__).resolve().parent
def get(p,default=None):
    return json.loads(p.read_text())if p.is_file()else default
def lines(p):
    if p.exists():
        with p.open()as f:
            for l in f:
                if l.endswith('\n'):yield json.loads(l)
def now():
    return dt.datetime.now(dt.timezone.utc)
def fresh_counts(home,locked):
    # Other budgets may already have generated code for the same text.
    hsh=Counter()
    for docs in get(locked)['docs'].values():hsh|=Counter(docs)
    generated=0;scored=0
    s=home.name.split('-')[-1]
    for doc,occurrences in hsh.items():
        part=hashlib.sha256(json.dumps(doc,ensure_ascii=False).encode()).hexdigest()[:24]
        for j in range(occurrences*3):
            x=f'impl/abc_readout/{s}/{j:03d}/{part}.json'
            generated+=int((home/x).is_file())
            scored+=int((home/'scored'/x.replace('/','_')).is_file())
    return generated,scored,sum(hsh.values())*3
def summarize():
    cutoff=now().timestamp()
    timed=[]
    network=Counter();tot=Counter()
    for home in sorted(HERE.glob('seed-*')):
        spent=Counter()
        age=0
        for r in lines(home/'usage.jsonl'):
            t=dt.datetime.fromisoformat(r['at']).timestamp();timed.append(t);age=max(age,t)
            stage=r['arm'].split('/')[-1]
            spent['calls']+=1
            spent[stage]+=r['input_tokens']+r['output_tokens']
            spent[r['kind']]+=1
        tot.update(spent)
        events=list(lines(home/'provider_events.jsonl'))
        network.update(r.get('http',r.get('error','other')) for r in events)
        branches=[]
        for name in ['set','wide','random']:
            p=home/name/'state.json'
            if p.is_file():
                z=get(p)
                branches.append(name+' '+str(len(z['members'])))
        for b in (36,72,144):
            p=home/'opt'/f'b{b}'
            if not p.is_dir():continue
            a=[len(get(p/str(j)/'native/history.json',[]))for j in range(3)]
            branches.append(f'opt{b} '+','.join(map(str,a)))
        for locked in sorted((home/'locked').glob('b*.json')):
            if (home/'test'/locked.name).exists():continue
            actual,scored,n=fresh_counts(home,locked)
            branches.append('fresh '+locked.stem+' (draws prepared/scored '+str(actual)+'/'+str(scored)+', '+str(n)+' in block incl. reuse)')
        done=','.join(sorted(p.stem for p in (home/'test').glob('b*.json')))
        h=get(home/'resource.json',{})
        mem=h.get('mem_pct','?');idle=h.get('idle','?')
        print(home.name[-5:],f"{spent['calls']:>5} calls · {spent['train']/1e6:.3f}M train / {spent['readout']/1e6:.3f}M test · {int(cutoff-age) if age else '-'}s ago · idle {idle}% mem {mem}%",'COOLING'if h.get('paused')else'',*branches,'tested',done or '-')
    if not timed:return
    elapsed=(cutoff-min(timed))/60
    counts=[round(sum(t>cutoff-u*60 for t in timed)/min(elapsed,u),1)for u in [5,30,120]]
    print('HKT',time.strftime('%m-%d %H:%M:%S'),f'Elapsed {elapsed:.1f}min, total {len(timed)} calls. Last 5/30/120min per minute',counts,dict(tot),dict(network),'GiB left',round(shutil.disk_usage(HERE).free/2**30,2))
    for p in HERE.glob('*.log'):
        if not p.stat().st_size:continue
        rows=p.read_text(errors='replace').splitlines()
        trace=[j for j,l in enumerate(rows)if 'Traceback (most recent call last)'in l]
        if trace and not any(l.startswith('complete ')for l in rows[trace[-1]:]):
            print('Inspect',p.name,'at',trace[-1]+1)
if __name__=='__main__':summarize()
