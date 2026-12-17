"""Validate the predeclared first-stage gate and repeat identical conditional training if it passes."""
import argparse
import fcntl
import math
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from statistics import fmean

import replicate_hybrid
import team_confirm
from assess import digest,read,write
from run_study import ROOT,train

OUT = ROOT/'team-replication'
SEEDS = replicate_hybrid.SEEDS
SALT = replicate_hybrid.SALT
BASE = replicate_hybrid.CONF
PLAN = dict(team_confirm.PLAN,panel=SALT,seeds=SEEDS,
            study='independent team replication',gate='stage 1 mean paired gain > 0 and wins on >=2 of 3 seeds')
STUDY = team_confirm.TeamStudy(SEEDS,ROOT/'team-native',OUT/'confirmation',BASE,
                               replicate_hybrid.CALL,'fair-replica-team',SALT,PLAN)


def passes(deltas):
    if set(deltas) != {'101','102','103'} or any(not math.isfinite(v) for v in deltas.values()):
        raise ValueError('Need three finite first-stage paired seed scores')
    return fmean(deltas.values())>0 and sum(v>0 for v in deltas.values())>=2


def stage_one_gate():
    file = team_confirm.ORIGINAL.out/'results.json'
    if not file.exists():
        return dict(status='pending',reason='first-stage team comparison incomplete')
    r=read(file)
    deltas=r['delta_by_seed']
    if not math.isclose(r['set_delta'],fmean(deltas.values()),abs_tol=1e-9):
        raise ValueError('Inconsistent first-stage team mean')
    return dict(status='pass' if passes(deltas) else 'fail',mean=r['set_delta'],paired_deltas=deltas,
                source=str(file.relative_to(ROOT)),source_sha256=sha256(file.read_bytes()).hexdigest())


def prelock():
    panel=read(BASE/'instances.json')
    archive_plan=read(replicate_hybrid.OUT/'protocol.json')
    if archive_plan['panel_salt']!=SALT or digest(panel)!=archive_plan['panel_digest']:
        raise ValueError('Replication panel or salt changed')
    plan=dict(training=PLAN,training_method_sha256=sha256((ROOT/'fair_team_train.py').read_bytes()).hexdigest(),
              panel_sha=digest(panel),stage_one_required='strict positive mean and at least two positive paired seed deltas',
              training_budget='all three starters and complete reused native anchor plus both full conditional chains',
              test_budget='attribute identical native trials to both methods; pair all other trials through shared model seeds')
    replicate_hybrid.lock_json(OUT/'protocol.json',plan)
    return plan


def main(command='run',workers=3):
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/'.driver.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        prelock()
        decision=stage_one_gate()
        if decision['status']!='pending':
            replicate_hybrid.lock_json(OUT/'decision.json',decision)
        print('First-stage conditional team replication rule:',decision,flush=True)
        if command=='validate' or decision['status']!='pass':
            return decision['status']
        if command=='report':
            return team_confirm.report(STUDY)
        if not (BASE/'results.json').exists():
            # The independent native/archive driver is restartable and serializes
            # its own training and readout; if another process is active this waits.
            replicate_hybrid.main('run',workers)
        jobs=[(f'replication-team-{s}', ['fair_team_train.py',str(s)]) for s in SEEDS]
        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(train,jobs))
        gain=team_confirm.run(workers,STUDY)
        summary=read(STUDY.out/'results.json')
        prev=read(BASE/'results.json')
        if summary['costs']['SkillOpt-training']!=prev['costs']['shared-training']:
            raise ValueError('Team control charged different training costs from independent native replication')
        if summary['costs']['SkillOpt-test']!=prev['costs']['SkillOpt']:
            raise ValueError('Team control charged different test costs from independent native replication')
        print('Independent conditional team paired gain:',gain,flush=True)
        return gain


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',nargs='?',default='run',choices=('run','report','validate'))
    p.add_argument('--workers',type=int,choices=(1,2,3,4),default=3)
    a=p.parse_args()
    main(a.command,a.workers)
