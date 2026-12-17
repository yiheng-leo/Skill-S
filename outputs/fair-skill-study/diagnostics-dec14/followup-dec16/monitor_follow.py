"""Inspect completed receipts without contacting CityU or reading any credentials."""
import datetime as dt,os,shutil,json,time
from pathlib import Path
from collections import Counter
HERE=Path(__file__).resolve().parent
def r(p,z=None):
    return json.loads(p.read_text())if p.exists()else z
def chains(base):
    # The wrapper saves its own history only after an entire chain is finished.
    # Read upstream checkpoints as well so a live chain never looks frozen.
    result=[]
    for i in range(3):
        b=base/str(i)
        if (b/'final.json').is_file():result.append('done');continue
        try:
            fast=len(r(b/'native'/'history.json',[]))
        except (json.JSONDecodeError,FileNotFoundError):
            result.append('writing')
            continue
        if fast or (b/'protocol.json').is_file():result.append(str(fast)+'/8')
        else:result.append('pending')
    return 'fast steps ['+', '.join(result)+']'
def progress(p):
    if (p/'end.json').exists() or (p/'done.json').exists():return 'done'
    if p.parent.name in ('rules','flow','allocation','token-window','original','clarified'):
        return '%d programs / %d scored'%(len(list(p.glob('impl/*/*/*/*.json'))),len(list(p.glob('cases/*.json'))))
    if p.parent.name=='screen':
        return 'first pass + recheck '+str(len(list(p.glob('g[1-5].json'))))+'/5 · scored '+str(len(list(p.glob('scored/*.json'))))
    if p.parent.name=='independent' and not (p/'frozen.json').exists():
        return 'no feedback '+str(len(r(p/'created/state.json',{}).get('members',[])))+'/18'
    if p.parent.name=='depth':
        return 'longer training '+str(len(r(p/'fit/state.json',{}).get('members',[])))+'/18 · scored '+str(len(list(p.glob('scored/*.json'))))
    if p.parent.name=='context':
        return 'SkillOpt '+chains(p/'native')+' · '+str(len(list(p.glob('scored/*.json'))))+' scored'
    if (p/'frozen.json').exists():
        return 'readout %d implemented / %d scored'%(len(list(p.glob('impl/follow_readout/*/*/*.json'))),len(list(p.glob('scored/*.json'))))
    steps=[]
    for m in ('set','opt','rewrite','prior','transfer','informed'):
        if (p/'exports'/(m+'.json')).exists():
            steps.append(m+' ✓')
        elif (p/m).exists():
            if m in ('opt','informed'):
                steps.append('SkillOpt '+chains(p/m))
            else:steps.append(m+' '+str(len(r(p/m/'state.json',{}).get('members',[])))+'/18')
    return ' '.join(steps) or 'initializing'
def usage(p):
    tallies=Counter()
    if (p/'usage.jsonl').exists():
        with (p/'usage.jsonl').open()as f:
            for line in f:
                if line.endswith('\n'):
                    item=json.loads(line)
                    tallies['calls']+=1
                    tallies['tokens']+=item['input_tokens']+item['output_tokens']
                    last=dt.datetime.fromisoformat(item['at']).timestamp()
                    tallies['recent']+=int(time.time()-last<60*20)
                    tallies['last']=last
    return tallies
def main():
    rows=[]
    tot=Counter()
    for base in [HERE,HERE/'rules',HERE/'flow',HERE/'context',HERE/'allocation',HERE/'token-window',HERE/'independent',HERE/'depth',HERE/'rewrite-check'/'original',HERE/'rewrite-check'/'clarified',HERE/'screen']:
        for p in sorted(base.glob('seed-*'if base==HERE else '9*')):
            if not p.is_dir() or (not (p/'usage.jsonl').exists() and not (p/'resource.json').exists()):continue
            label=p.name.removeprefix('seed-')
            if base!=HERE:label=base.name+' '+label
            u=usage(p);tot.update(u);v=r(p/'resource.json',{})
            if not v and base.name in ('original','clarified'):
                v=r(base.parent/('clarified' if base.name=='original' else 'original')/p.name/'resource.json',{})
            now=progress(p)
            checked=' ' if now=='done'else ('%ds · '%int(time.time()-u['last']) if u.get('last') else '')+('idle %.0f%% · mem %.0f%%'%(v['idle'],v['mem_pct']) if v else '')
            if v.get('paused') and now!='done':checked+=' · cooling'
            rows.append(f"| {label} | {now} | {u['calls']:,} | {u['tokens']:,} | {checked} |")
    top=f"{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} HKT · {tot['calls']:,} new calls · {tot['tokens']:,} tokens · {tot['recent']/20:.1f}/min last 20 min · {shutil.disk_usage(HERE).free/2**30:.2f} GiB free"
    print(top)
    for rr in rows:
        if ' done 'not in rr:print(rr)
    count=sum(' done 'in rr for rr in rows)
    status=f'Model runs completed {count} / {len(rows)}. Local checks are tracked separately.'
    print(status)
    checks=[]
    # Distinct saved programs for this frozen panel. The first 521 behavior
    # records describe the older A/B/C panel. They live in the same directory.
    for label,base,start,n,table in [
        ('Decisions on the same inputs','behavior',521,709,'behavior_confirm_summary'),
        ('Bin packing on longer sequences','packing-transfer',0,206,'packing_transfer_summary')]:
        saved=len(list((HERE/base/'cache').glob('*.json')))-start
        if saved<0:continue
        ready=(HERE/'tables'/(table+'.csv')).exists()
        desc='scores ready'if ready else 'waiting for all scores'
        msg=f'{label} · {saved} / {n} programs saved · {desc}'
        print(msg)
        checks.append('- '+msg)
    if not rows:return
    msg='\n'.join(['# Skill-S follow-up','',top,'',status,'',*checks,'',
        'The local checks use saved code and make no model calls. One packing program runs on 60 streams. Long streams can take several minutes per program.',
        '','These are newly metered replies only. Comparison tables charge shared work to each method.', '',
        'Each SkillOpt chain has eight fast updates, three slow update opportunities and its initial evaluation. The progress count shows fast steps only. A completed chain has used all 12 opportunities, including any cached results. The second number for depth and screening counts test programs scored after training.',
        '','| Seed | Stage | Calls | Tokens | Last call and host |','|---|---|---:|---:|---|',*rows,''])
    root=HERE/'tables';root.mkdir(exist_ok=True)
    f=root/'.status'
    f.write_text(msg)
    f.replace(root/'STATUS.md')
if __name__=='__main__':main()

