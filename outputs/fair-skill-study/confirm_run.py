"""Locked confirm comparison runner. No live inference except when explicitly launched with 'run'."""
import os
for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import sys,hashlib,json,time,fcntl
from assess import ROOT,read,digest,make_panel,write
from replicate_hybrid import lock_json,cases_in,fingerprint
from run_study import train as launch
from run_gap import Stage,fresh
from measure_round import fetch,report
from confirm_native import SEEDS,COHORTS,OUT,check_inputs,disk_guard
import confirm_skill as method
import fair_shared as shared
ARM='fair-confirm-readout'
class S(Stage):
    @property
    def out(self):return OUT/self.name
def stages():
    return [S('cohort-'+str(b),s,36,3,40,'confirm-complement-v1/2026-12-13/'+str(b),ARM,('initial','native','set','individual')) for b,s in COHORTS.items()]
def inputs():
    files=['confirm_skill.py','mechanism.py','forward_skill.py','forward_run.py','precision_native.py','extra_confirm.py','confirm_native.py','precision_check.py','confirm_run.py','measure_round.py','confirm-study/protocol.md','neutral-study/common.json','wiki-study/decision.md','instances.json','fair_shared.py','native_baseline.py','assess.py','run_gap.py','stable_choice.py','paired_train.py','reading/replication_gap.py']
    return {f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files}
def guard():
    disk_guard()
    resources=ROOT/'wiki-study/resources'
    if (resources/'finished').exists() or time.time()-(resources/'latest.json').stat().st_mtime>180:
        raise SystemExit('Resource monitor required before resuming')
def prepare():
    guard();start=check_inputs()
    path=OUT/'locked.json'
    if path.exists():
        plan=read(path)
        assert inputs()==plan['files'] and plan['starters']==digest(start)
        for st in stages():assert digest(read(st.out/'instances.json'))==plan['panels'][st.name]
        return plan
    prev=set();ledger={}
    # Read only case manifests, never previous case scores.
    for folder,dirs,files in os.walk(ROOT.parent):
        q=Path(folder)
        dirs[:]=[n for n in dirs if n not in ('calls','scores','program-scores','records','logs','locks','__pycache__','confirm-study','.git','node_modules')]
        for f in files:
            if f not in ('instances.json','panel.json','panels.json','cases.json','locked.json'):continue
            p=q/f
            panel=[c for c in cases_in(read(p)) if ('items' in c or 'coordinates' in c)]
            if not panel:continue
            prev.update(map(fingerprint,panel));ledger[str(p.relative_to(ROOT.parent))]=len(panel)
    assert len(prev)>=456 and any('deployment/locked' in k for k in ledger)
    plan=dict(files=inputs(),seeds=list(SEEDS),panels={},starters=digest(start),prior_distinct=len(prev),prior=ledger)
    for st in stages():
        items=make_panel(shared.benchmarks,panel_key=st.salt)
        panel=[dict(c,id=c['id'].replace('confirm-',st.name+'-')) for c in items]
        ids=set(map(fingerprint,panel))
        assert len(ids)==120 and not ids & prev
        prev.update(ids)
        lock_json(st.out/'instances.json',panel)
        plan['panels'][st.name]=digest(panel)
    lock_json(path,plan)
    return plan
def select(pool,anchor):
    scores={}
    for x in pool:scores.setdefault(x['skill'],x['individual'])
    best=sorted(scores,key=lambda t:-scores[t])[:3]
    fill=iter(t for t in best if t not in anchor)
    return [t if t in best else next(fill) for t in anchor]
def anchor(texts,starts):
    # Only Skill-S may change its display order. The native arm has its fixed chain slots.
    assert len(set(texts))==len(texts)==3
    new=iter(t for t in texts if t not in starts)
    return [s if s in texts else next(new) for s in starts]
def freeze(st,plan):
    docs={m:{} for m in st.methods}
    for seed in st.seeds:
        p=OUT/f'seed-{seed}';key=str(seed)
        starts=check_inputs()
        docs['initial'][key]=starts
        native=[]
        for j in range(3):
            base=p/f'chain-{j}'
            text=read(base/'final.json')['skill']
            assert text==(base/'native/best_skill.md').read_text()
            assert starts[j]==(base/'initial.md').read_text()
            native.append(text)
        docs['native'][key]=native
        state=read(p/'set/state.json')
        assert len(state['members'])==18 and len(state['history'])==36
        assert [m['skill'] for m in state['members'][:3]]==starts
        team=[]
        for i,row in enumerate(state['rounds']):
            pool=list(team)+state['members'][3*i:3*i+3]
            team=method.choose(pool)
            assert [m['id'] for m in team]==row['retained']
        assert list(team)==read(p/'set/final.json')['docs']
        docs['set'][key]=anchor([m['skill'] for m in team],starts)
        docs['individual'][key]=select(pool,docs['set'][key])
        assert all(len(v[key])==3 and all(t.strip() for t in v[key]) for v in docs.values())
    meta=dict(lock=digest(plan),panel_sha=plan['panels'][st.name])
    f=dict(plan=meta,docs=docs,signature=digest([meta,docs]))
    lock_json(st.out/'frozen.json',f)
    return f
def jobs():
    for seed in SEEDS:
        p=OUT/f'seed-{seed}'
        if not (p/'set/final.json').exists():yield f'confirm-{seed}-set',['-B','confirm_skill.py',str(seed)]
        for j in range(3):
            if not (p/f'chain-{j}/final.json').exists():yield f'confirm-{seed}-native-{j}',['-B','confirm_native.py','run',str(seed),str(j)]
def live(job):
    guard()
    launch(job)
def assess_all():
    by={}
    for st in stages():
        fetch(st.out,by,read(st.out/'instances.json'))
    report(by,'set',OUT)
def run():
    guard()
    with (OUT/'driver.lock').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        plan=prepare()
        with ThreadPoolExecutor(2) as ex:
            list(ex.map(live,list(jobs())))
        assert not list(jobs())
        assert prepare()==plan
        paired=[(st,freeze(st,plan)) for st in stages()]
        raw=shared.llm
        def model(tag,*args,**kw):
            guard()
            parts=tag.split('/')
            assert parts[0]==ARM and len(parts)==8 and parts[5]=='inner' and 'seed' not in kw
            num=int(shared.digest([ARM,*parts[1:4],*parts[-2:]])[:7],16)
            return raw(tag,*args,seed=num,**kw)
        with patch.object(shared,'llm',model):
            for st,frozen in paired:
                if not (st.out/'scores.json').exists(): fresh(st,frozen,2)
                print(st.name,'scores recorded',flush=True)
        assess_all()
if __name__=='__main__':
    if sys.argv[1]=='prepare':
        p=prepare()
        print(p['panels'],p['prior_distinct'],digest(p),len(list(jobs())))
    elif sys.argv[1]=='run':run()
    elif sys.argv[1]=='results':assess_all()
