"""Compare paired CS/LS proposal prompts and output budgets on the replication panel."""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from statistics import fmean
import json

from assess import ROOT,FAMILIES,NSLOTS,REPS,digest,interval,metrics,read,write,score_draw
from replicate_hybrid import CONF,SEEDS,CALL,lock_json
from report import count_row
from run_study import train
import format_study
import skills_train

OUT=ROOT/'format-control'
RESULT=OUT/'confirmation'
NAMES=('original','open','native')
METHOD_CALL={'original':'fair-original-confirm','open':'fair-format-confirm','native':CALL}
TRAIN={'original':'fair-skills','open':'fair-format','native':'fair-skillopt'}
PAIRS=(('open','original'),('original','native'),('open','native'))


def plan():
    data=dict(seeds=SEEDS,opportunities=36,slots=3,heuristic_drafts=2,fresh_draws=3,
              panel_hash=read(ROOT/'replication/protocol.json')['panel_digest'],primary='open_minus_original',
              protocol_md_sha=digest((OUT/'protocol.md').read_text()),
              proposer={'original':{'system':skills_train.SYSTEM,'max_tokens':600},
                        'open':{'system':format_study.SYSTEM,'max_tokens':1800}},
              tag_priority=('native','open','original'),training_panel_hash=digest(read(ROOT/'instances.json')))
    lock_json(OUT/'protocol.json',data)
    return data


def freeze():
    setup=plan()
    docs={m:{} for m in NAMES}
    for s in SEEDS:
        k=str(s)
        for m,n,p in [('original','skills',skills_train.PROTOCOL),('open','format-study','open-format-csls-v1')]:
            directory=ROOT/n/f'seed-{s}'
            state=read(directory/'state.json'); final=read(directory/'final.json')
            assert state['config']['protocol']==final['config']['protocol']==p and len(state['history'])==36
            assert state['rounds'][-1]['retained']==[r['id'] for r in final['docs']]
            docs[m][k]=[r['skill'] for r in final['docs']]
        docs['native'][k]=[read(ROOT/'skillopt'/f'seed-{s}'/f'chain-{j}'/'final.json')['skill'] for j in range(NSLOTS)]
        assert all(len(set(docs[m][k]))==3 for m in NAMES)
        lock_json(OUT/f'seed-{s}'/'final.json',dict(seed=s,docs=[dict(slot=j,skill=text) for j,text in enumerate(docs['original'][k])]))
    frozen=dict(plan=setup,docs=docs,signature=digest([setup,docs]))
    lock_json(OUT/'frozen.json',frozen)
    return frozen


def test_tag(docs,m,s,j,r):
    text=docs[m][str(s)][j]
    shared=next(key for key in ('native','open','original') if docs[key][str(s)][j]==text)
    return f'{METHOD_CALL[shared]}/{s}/{j}/{r}/{digest(text)[:24]}'


def draws(frozen,workers):
    import fair_shared as shared
    panel=read(CONF/'instances.json')
    if digest(panel)!=frozen['plan']['panel_hash']:
        raise ValueError('Replication test panel changed')
    docs=frozen['docs']; jobs=[]; unique={}
    for m,s,j,r in product(NAMES,SEEDS,range(NSLOTS),range(1,REPS+1)):
        text=docs[m][str(s)][j]
        tag=test_tag(docs,m,s,j,r)
        jobs.append((m,s,j,r,text,tag))
        unique[tag]=text
    def generate(pair):
        tag,text=pair
        record=shared.evaluate(tag,text,mode='sequential')
        if record['skill']!=text or record['tag']!=tag or record['mode']!='sequential':
            raise ValueError(f'Wrong implementation for {tag}')
        return tag,record['sources']
    with ThreadPoolExecutor(workers) as pool:
        code=dict(pool.map(generate,unique.items()))
    scored={}
    for tag,sources in code.items():
        arm=tag.split('/')[0]
        cache={CALL:CONF,METHOD_CALL['open']:format_study.OUT/'confirmation',METHOD_CALL['original']:RESULT}[arm]
        # Read prior results if available; write new independent replays for this
        # comparison only, since score_draw may create entries in its output.
        if cache!=RESULT:
            from_cache=True
            for family in FAMILIES:
                cases=[c for c in panel if c['family']==family]
                key=digest([sources[family],cases,'batch8','score-v1'])
                from_cache &= (cache/'program-scores'/f'{key}.json').exists()
            if not from_cache:
                cache=RESULT
        scored[tag]=score_draw(sources,panel,shared,output=cache)
    bank={m:defaultdict(list) for m in NAMES}
    for m,s,j,r,text,tag in jobs:
        vec,errors=scored[tag]
        bank[m][str(s)].append(dict(method=m,seed=s,slot=j,rep=r,tag=tag,skill_sha=digest(text),
                                   scores=vec,errors=errors,sources=code[tag]))
    write(RESULT/'scores.json',dict(signature=frozen['signature'],panel_hash=digest(panel),results=bank))


def ledger(raw):
    costs=defaultdict(Counter)
    owners=defaultdict(set)
    for m,bank in raw.items():
        for rows in bank.values():
            for row in rows:
                owners[row['tag']].add(m)
    seen=set()
    wanted={str(s) for s in SEEDS}
    for line in (ROOT/'usage.jsonl').read_text().splitlines():
        row=json.loads(line);p=Path(row['path']);parts=p.parts
        if len(parts)<3 or parts[2] not in wanted:
            continue
        arm=parts[1]
        if arm in ['fair-common',*TRAIN.values()]:
            for m in NAMES:
                if arm in ('fair-common',TRAIN[m]):count_row(costs[m+'-training'],row)
        elif arm in METHOD_CALL.values():
            tag=str(p.parent.parent.parent.relative_to('calls'))
            if tag in owners:
                if p in seen:
                    raise ValueError(f'Double billing for paired readout: {p}')
                seen.add(p);count_row(costs['physical-test'],row)
                for m in owners[tag]:
                    count_row(costs[m+'-test'],row)
    for m in NAMES:
        assert costs[m+'-test']['heuristic']==len(SEEDS)*NSLOTS*REPS*len(FAMILIES)*2
    assert costs['physical-test']['heuristic']==len(owners)*len(FAMILIES)*2
    return costs


def report():
    panel=read(CONF/'instances.json');frozen=read(OUT/'frozen.json');raw=read(RESULT/'scores.json')
    assert digest([plan(),frozen['docs']])==raw['signature']==frozen['signature']
    assert raw['panel_hash']==digest(panel)==frozen['plan']['panel_hash']
    data=raw['results'];by={m:{} for m in NAMES}
    for m,s in product(NAMES,SEEDS):
        k=str(s)
        rows=data[m][k]
        for row in rows:
            j,r=row['slot'],row['rep']
            assert row['seed']==s and row['tag']==test_tag(frozen['docs'],m,s,j,r)
            assert row['skill_sha']==digest(frozen['docs'][m][k][j])
        by[m][k]=metrics(rows,panel)
    means={}
    for m in NAMES:
        means[m]={k:fmean(by[m][str(s)][k] for s in SEEDS) for k in ('set','best_single','gain')}
        means[m]['by_family']={f:fmean(by[m][str(s)]['by_family'][f] for s in SEEDS) for f in FAMILIES}
    contrasts={}
    for a,b in PAIRS:
        ds={str(s):by[a][str(s)]['set']-by[b][str(s)]['set'] for s in SEEDS}
        df={f:means[a]['by_family'][f]-means[b]['by_family'][f] for f in FAMILIES}
        dv=[fmean(by[a][str(s)]['per_instance_set'][i]-by[b][str(s)]['per_instance_set'][i] for s in SEEDS) for i in range(len(panel))]
        contrasts[a+'_minus_'+b]=dict(set_delta=fmean(ds.values()),delta_by_seed=ds,delta_by_family=df,
                                      conditional_case_interval_95=interval(dv,panel))
    costs=ledger(data)
    write(RESULT/'results.json',dict(means=means,by_seed=by,contrasts=contrasts,costs=costs,
                                     signature=raw['signature'],panel_hash=raw['panel_hash']))
    print('Joint proposer-format + token-limit contrast:',contrasts['open_minus_original'],flush=True)
    return contrasts


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('command',choices=('validate','train','freeze','evaluate','report','run'),default='run',nargs='?')
    cli.add_argument('--workers',choices=(1,2,3,4),type=int,default=3)
    a=cli.parse_args()
    plan()
    if a.command in ('train','run'):
        with ThreadPoolExecutor(a.workers) as pool:
            list(pool.map(train,[(f'format-control-{s}', ['skills_train.py',str(s)]) for s in SEEDS]))
    if a.command in ('freeze','evaluate','run'):
        obj=freeze()
    if a.command in ('evaluate','run'):
        draws(obj,a.workers)
    if a.command in ('report','evaluate','run'):
        report()
