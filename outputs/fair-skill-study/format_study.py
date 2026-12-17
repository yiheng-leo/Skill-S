"""Check whether allowing one skill to record concrete learned examples improves CS/LS."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from statistics import fmean

from assess import ROOT, NSLOTS, REPS, digest, read, write, score_draw, summary
from replicate_hybrid import SEEDS, CONF as CONTROL, CALL, lock_json
from report import count_row
from run_study import train as run_job
from skills_train import train as train_set

OUT = ROOT / 'format-study'
SYSTEM = """Write one standalone English skill for an agent designing single constructive heuristics. Organize it around one coherent decision principle. Use the evidence in the prompt to decide how much detail it needs. You may preserve concrete formulas, short pseudocode, worked decisions, or problem names when they help another agent implement what was learned. Do not impose a fixed chapter for each benchmark. State what observable information triggers an action, which feasible action wins, and how to act if the information is missing. Preserve useful details during revision. Avoid instance identifiers, benchmark scores and instructions that assume another skill will be available. Return only the skill text."""
PLAN = dict(seeds=list(SEEDS), algorithm='unchanged CS/LS, training evidence, set merit and initialization',
            change='replace the 100–240 word/name prohibition with evidence-led format and 1800 output token limit',
            operator_system=SYSTEM, candidate_slots=36, inner_drafts=2, draws=3, slots=3,
            primary='set score difference to full native SkillOpt on matched new training seeds and replication panel',
            secondary='gain over best fixed skill', data='no replication or team confirmation scores observed before registering',
            comparison='A new Skill-S vs native test. No causal estimate of the format change without a matched original Skill-S arm.')

def freeze_plan():
    lock_json(OUT/'protocol.json',dict(PLAN,panel_digest=read(ROOT/'replication'/'protocol.json')['panel_digest']))

def train_one(seed):
    import fair_shared as env
    freeze_plan()
    return train_set(seed, env, OUT/f'seed-{seed}', protocol='open-format-csls-v1',
                     arm='fair-format', system=SYSTEM, proposal_tokens=1800)

def train_all():
    freeze_plan()
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(run_job, [(f'format-{s}', ['format_study.py','seed',str(s)]) for s in SEEDS]))
    docs={str(s):[d['skill'] for d in read(OUT/f'seed-{s}'/'final.json')['docs']] for s in SEEDS}
    assert all(len(set(d))==NSLOTS for d in docs.values())
    lock_json(OUT/'frozen.json',dict(docs=docs, signature=digest([PLAN,docs])))

def assess_format():
    import fair_shared as env
    from pathlib import Path
    import json
    frozen=read(OUT/'frozen.json')
    panel=read(CONTROL/'instances.json')
    assert frozen['signature']==digest([PLAN,frozen['docs']])
    assert digest(panel)==read(OUT/'protocol.json')['panel_digest']
    jobs=list(product(SEEDS,range(NSLOTS),range(1,REPS+1)))
    def draw(job):
        s,j,r=job
        skill=frozen['docs'][str(s)][j]
        native=read(ROOT/'skillopt'/f'seed-{s}'/f'chain-{j}'/'final.json')['skill']
        prefix=CALL if native==skill else 'fair-format-confirm'
        tag=f'{prefix}/{s}/{j}/{r}/{digest(skill)[:24]}'
        ev=env.evaluate(tag,skill)
        assert ev['skill']==skill and ev['mode']=='sequential'
        return dict(seed=s,slot=j,rep=r,tag=tag,skill_sha=digest(skill),sources=ev['sources'])
    with ThreadPoolExecutor(3) as pool:
        draws=list(pool.map(draw,jobs))
    bank=defaultdict(list)
    for row in draws:
        row['scores'],row['errors']=score_draw(row['sources'],panel,env,output=OUT/'confirmation')
        bank[str(row['seed'])].append(row)
    write(OUT/'confirmation'/'draws.json',dict(signature=frozen['signature'],panel_hash=digest(panel),results=bank))
    if not (CONTROL/'results.json').exists():
        return
    control=read(CONTROL/'scores.json')
    control_docs=read(CONTROL/'frozen.json')
    assert control['signature']==control_docs['signature']==digest([control_docs['plan'],control_docs['docs']])
    assert control['panel_hash']==digest(panel)
    baseline=control['results']['SkillOpt']
    result=summary({'Skill-S':bank,'SkillOpt':baseline},panel,seeds=SEEDS)
    charges=defaultdict(Counter)
    used_tags={m:{r['tag'] for rows in data.values() for r in rows} for m,data in [('format',bank),('native',baseline)]}
    for line in (ROOT/'usage.jsonl').read_text().splitlines():
        record=json.loads(line)
        path=Path(record['path'])
        if len(path.parts)<3 or path.parts[2] not in {str(s) for s in SEEDS}: continue
        arm=path.parts[1]
        for m,source in [('format','fair-format'),('native','fair-skillopt')]:
            if arm in ('fair-common',source):count_row(charges[m+'-training'],record)
            if arm in (CALL,'fair-format-confirm') and str(path.parent.parent.parent.relative_to('calls')) in used_tags[m]:
                count_row(charges[m+'-test'],record)
    assert all(charges[m+'-test']['heuristic']==162 for m in used_tags)
    result['costs']=charges
    write(OUT/'confirmation'/'results.json',result)
    print('Open skill format vs full native',result['paired_set_delta_Skill_S_minus_SkillOpt'],result['paired_per_seed'],flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('register','train','seed','assess'))
    parser.add_argument('seed',nargs='?',type=int,choices=SEEDS)
    args=parser.parse_args()
    if args.stage=='seed':train_one(args.seed)
    elif args.stage=='train':train_all()
    elif args.stage=='register':freeze_plan()
    else:assess_format()
