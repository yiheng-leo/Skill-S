"""Gate a change to CS/LS family selection on fresh development cases; test fixed promoted method once."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from statistics import fmean
import fcntl
import json

from assess import ROOT,FAMILIES,NSLOTS,digest,interval,make_panel,metrics,read,score_draw,write
from replicate_hybrid import cases_in,fingerprint,lock_json
from report import count_row
from run_study import train

OUT=ROOT/'recoverable'


@dataclass(frozen=True)
class Stage:
    name: str
    seeds: tuple
    slots: int
    repeats: int
    maps_per_family: int
    salt: str
    namespace: str
    methods: tuple

    @property
    def out(self):
        return OUT/self.name


PILOT=Stage('pilot',(101,102,103),12,2,12,'gap-csls-unseen-dev-36-20261212/v1','fair-gap-dev',('gap','original'))
FINAL=Stage('confirmation',(201,202,203),36,3,40,'gap-csls-independent-confirmation-120-20261212/v1','fair-gap-final',('gap','original','native'))


def panels():
    import fair_shared as env
    prior=set(); manifests={}
    for p in ROOT.parent.rglob('instances.json'):
        if OUT in p.parents: continue
        rows=list(cases_in(read(p)))
        prior.update(map(fingerprint,rows))
        manifests[str(p.relative_to(ROOT.parent))]=len(rows)
    plans={}
    for st in (PILOT,FINAL):
        panel=make_panel(env.benchmarks,panel_key=st.salt)
        panel=[dict(c,id=c['id'].replace('confirm-',f'gap-{st.name}-',1))
               for f in FAMILIES for c in [v for v in panel if v['family']==f][:st.maps_per_family]]
        keys=set(map(fingerprint,panel))
        if len(keys)!=len(panel) or keys & prior:
            raise ValueError(f'{st.name} maps overlap or contain duplicates.')
        prior.update(keys)
        plan=dict(seeds=st.seeds,opportunities=st.slots,independent_draws=st.repeats,inner_drafts=2,
                  salt=st.salt,panel_sha=digest(panel),methods=st.methods,training_panels=digest(env.CASES),
                  protocol_sha=digest((OUT/'protocol.md').read_text()),gate='mean >= 0.50 and at least two positive seeds')
        lock_json(st.out/'protocol.json',plan)
        lock_json(st.out/'instances.json',panel)
        plans[st.name]=plan
    write(OUT/'map-audit.json',dict(previous_manifests=manifests,unique_prior_excluding_new=len(prior)-156,
                                     new_dev_cases=36,new_confirmation_cases=120,overlap=0))
    return plans


def train_gap(st,workers):
    jobs=[(f'gap-{st.name}-{s}',['gap_train.py',str(s),'--rounds',str(st.slots//3-1)]) for s in st.seeds]
    if st==FINAL:
        for s in st.seeds:
            if not (ROOT/'skills'/f'seed-{s}'/'final.json').exists():
                jobs.append((f'gap-control-original-{s}',['skills_train.py',str(s)]))
            for j in range(3):
                if not (ROOT/'skillopt'/f'seed-{s}'/f'chain-{j}'/'final.json').exists():
                    jobs.append((f'gap-control-native-{s}-{j}',['native_baseline.py',str(s),str(j)]))
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(train,jobs))


def documents(st,plan):
    docs={m:{} for m in st.methods}
    for s in st.seeds:
        k=str(s)
        state=read(ROOT/'skills'/f'seed-{s}'/'state.json')
        rnd=state['rounds'][st.slots//3-1]
        assert rnd['generation']==st.slots//3-1 and len(rnd['retained'])==3
        members={r['id']:r for r in state['members']}
        docs['original'][k]=[members[j]['skill'] for j in rnd['retained']]
        gap=read(OUT/f'seed-{s}'/('r3.json' if st==PILOT else 'final.json'))
        docs['gap'][k]=[v['skill'] for v in sorted(gap['docs'],key=lambda x:x['slot'])]
        if 'native' in st.methods:
            docs['native'][k]=[read(ROOT/'skillopt'/f'seed-{s}'/f'chain-{j}'/'final.json')['skill'] for j in range(3)]
        if any(len(set(docs[m][k]))!=3 for m in st.methods):
            raise ValueError('Expected three distinct skills each.')
    obj=dict(plan=plan,docs=docs,signature=digest([plan,docs]))
    lock_json(st.out/'frozen.json',obj)
    return obj


def fresh(st,frozen,workers):
    import fair_shared as env
    panel=read(st.out/'instances.json')
    assert digest(panel)==frozen['plan']['panel_sha']
    tags={}
    jobs=[]
    for s,j,r,m in product(st.seeds,range(3),range(1,st.repeats+1),st.methods):
        text=frozen['docs'][m][str(s)][j]
        tag=f'{st.namespace}/{s}/{j}/{r}/{digest(text)[:24]}'
        jobs.append((m,s,j,r,tag))
        tags[tag]=text
    def run_one(item):
        tag,text=item
        record=env.evaluate(tag,text,mode='sequential')
        assert record['skill']==text and record['tag']==tag and record['mode']=='sequential'
        return tag,record['sources']
    with ThreadPoolExecutor(workers) as pool:
        sources=dict(pool.map(run_one,tags.items()))
    scores={tag:score_draw(src,panel,env,output=st.out) for tag,src in sources.items()}
    data={m:defaultdict(list) for m in st.methods}
    for m,s,j,r,tag in jobs:
        vals,errs=scores[tag]
        data[m][str(s)].append(dict(method=m,seed=s,slot=j,rep=r,tag=tag,skill_sha=digest(tags[tag]),
                                    sources=sources[tag],scores=vals,errors=errs))
    write(st.out/'scores.json',dict(signature=frozen['signature'],panel_hash=digest(panel),results=data))


def costs(st,bank,ledger=None):
    arms={'fair-gap':'gap','fair-skills':'original','fair-skillopt':'native'}
    owners=defaultdict(set)
    for m in st.methods:
        for rows in bank[m].values():
            for r in rows:owners[r['tag']].add(m)
    billed=defaultdict(Counter)
    seen=set()
    for line in (ledger or ROOT/'usage.jsonl').read_text().splitlines():
        row=json.loads(line);p=Path(row['path']);parts=p.parts
        if len(parts)<4 or parts[2] not in {str(s) for s in st.seeds}:continue
        arm=parts[1]
        if arm=='fair-common':
            for m in st.methods: count_row(billed[m+'-training'],row)
            count_row(billed['physical-training'],row)
        elif arms.get(arm) in st.methods:
            if arm!='fair-skillopt':
                if not (parts[3].startswith('s') and parts[3][1:].isdigit()):raise ValueError(f'Unexpected training path {p}')
                if int(parts[3][1:])>st.slots:continue
            count_row(billed[arms[arm]+'-training'],row)
            count_row(billed['physical-training'],row)
        elif arm==st.namespace:
            tag=str(p.parent.parent.parent.relative_to('calls'))
            if not owners.get(tag) or p in seen:raise ValueError(f'Unknown or duplicated request {p}')
            seen.add(p)
            count_row(billed['physical-test'],row)
            for m in owners[tag]:count_row(billed[m+'-test'],row)
    for m in st.methods:
        assert billed[m+'-test']['heuristic']==len(st.seeds)*3*st.repeats*3*2
    assert billed['physical-test']['heuristic']==len(owners)*6
    return billed


def report(st):
    frozen=read(st.out/'frozen.json');raw=read(st.out/'scores.json');panel=read(st.out/'instances.json')
    assert digest([read(st.out/'protocol.json'),frozen['docs']])==raw['signature']==frozen['signature']
    assert digest(panel)==raw['panel_hash']==frozen['plan']['panel_sha']
    data=raw['results'];by={m:{} for m in st.methods};means={}
    for m in st.methods:
        for s in st.seeds:
            k=str(s);rows=data[m][k]
            for r in rows:
                sha=digest(frozen['docs'][m][k][r['slot']])
                assert r['skill_sha']==sha and r['tag']==f"{st.namespace}/{s}/{r['slot']}/{r['rep']}/{sha[:24]}"
            by[m][k]=metrics(rows,panel,n_reps=st.repeats)
        means[m]={a:fmean(by[m][str(s)][a] for s in st.seeds) for a in ('set','best_single','gain')}
        means[m]['by_family']={f:fmean(by[m][str(s)]['by_family'][f] for s in st.seeds) for f in FAMILIES}
    contrast={}
    for a,b in [('gap','original')]+([('gap','native'),('original','native')] if st==FINAL else []):
        ds={str(s):by[a][str(s)]['set']-by[b][str(s)]['set'] for s in st.seeds}
        dv=[fmean(by[a][str(s)]['per_instance_set'][i]-by[b][str(s)]['per_instance_set'][i] for s in st.seeds) for i in range(len(panel))]
        contrast[a+'_minus_'+b]=dict(set_delta=fmean(ds.values()),delta_by_seed=ds,
            delta_by_family={f:means[a]['by_family'][f]-means[b]['by_family'][f] for f in FAMILIES},
            conditional_case_interval_95=interval(dv,panel))
    result=dict(means=means,by_seed=by,contrasts=contrast,costs=costs(st,data),panel_hash=digest(panel),signature=frozen['signature'])
    if st==PILOT:
        d=contrast['gap_minus_original']
        result['advance']=d['set_delta']>=.5 and sum(v>0 for v in d['delta_by_seed'].values())>=2
    write(st.out/'results.json',result)
    print(st.name,'set scores',{m:means[m]['set'] for m in st.methods},'differences',contrast,
          'advanced',result.get('advance'),flush=True)
    return result


def evaluate(st,setup,workers):
    train_gap(st,workers)
    frozen=documents(st,setup)
    fresh(st,frozen,workers)
    return report(st)


def main(command,workers):
    setups=panels()
    if command=='validate':return
    if command=='report':
        report(PILOT)
        if (FINAL.out/'scores.json').exists():report(FINAL)
        return
    with (OUT/'.driver.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        pilot=evaluate(PILOT,setups['pilot'],workers)
        if command=='pilot' or not pilot['advance']:return
        return evaluate(FINAL,setups['confirmation'],workers)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('command',nargs='?',choices=('validate','pilot','run','report'),default='run')
    cli.add_argument('--workers',type=int,choices=(1,2,3,4),default=3)
    a=cli.parse_args();main(a.command,a.workers)
