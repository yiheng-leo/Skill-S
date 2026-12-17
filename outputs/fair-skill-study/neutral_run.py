"""Reproduce two prospectively locked shared-prior comparisons. Run prepare offline, then run."""
import argparse,hashlib,json,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from run_study import train
from neutral_train import ROOT,initial
from neutral_compare import run as readout,stage_for
import neutral_control as control

OUT=ROOT/'neutral-study'
SOURCES=['neutral_control.py','neutral_run.py','neutral_train.py','neutral_harness.py','neutral_compare.py',
         'contract_skill.py','native_baseline.py','fair_shared.py','paired_train.py','skills_train.py','assess.py',
         'run_gap.py','run_study.py','neutral-study/protocol.md','wiki-study/decision.md','instances.json']
def prepare():
    vendor=Path(__file__).resolve().parents[2] / 'references/SkillOpt'
    rev=subprocess.check_output(['git','-C',str(vendor),'rev-parse','HEAD'],text=True).strip()
    assert rev=='1729976294d07511131d391063da5fce22353d60'
    assert not subprocess.check_output(['git','-C',str(vendor),'status','--porcelain','--untracked-files=no'])
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES}
    control.freeze(OUT/'common.json',initial())
    for block in [301,401]:
        control.prepare(block,OUT/'common.json')
        readout(stage_for(block),'prepare')
    panels={str(c):control.read(stage_for(c).out/'plan.json') for c in [301,401]}
    frozen=dict(training_code=hashes,skillopt=rev,panels=panels)
    control.freeze(OUT/'locked.json',frozen)
    print('Protocol lock',hashlib.sha256((OUT/'locked.json').read_bytes()).hexdigest(),flush=True)
def ready():
    p=ROOT/'wiki-study'/'resources'/'latest.json'
    if p.exists() and time.time()-p.stat().st_mtime<180:
        status=control.read(p)
        return not status['paused_for']
    raise RuntimeError('Check resource guard before starting more workers')
def job(arg):
    while not ready():time.sleep(20)
    train(arg)
def execute():
    for b in [301,401]:
        stage=stage_for(b)
        prior=ROOT/'neutral-native'/stage.name/'starters.json'
        batch=control.jobs(b,prior)
        # Interleave native training and Skill-S, limited to three workers.
        combined=[]
        for i,s in enumerate(stage.seeds):
            combined.append((f'neutral-skills-{s}',['neutral_train.py',str(s)]))
            combined+=batch[3*i:3*i+3]
        with ThreadPoolExecutor(3) as ex:list(ex.map(job,combined))
        while not ready():time.sleep(20)
        readout(stage,'score',workers=3)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=('prepare','run'))
    args=p.parse_args()
    if args.stage=='run':assert (OUT/'locked.json').exists()
    prepare()
    if args.stage=='run':execute()
