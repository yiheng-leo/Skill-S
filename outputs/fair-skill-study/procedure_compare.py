"""Compare reviewed CS/LS proposals against the paired original and full SkillOpt."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import json

from assess import ROOT, digest, read, write, score_draw
from replicate_hybrid import lock_json
from run_study import train
from report import count_row
import wiki_compare as compare

OUT = compare.OUT / 'procedure'
METHODS = ('original','native','procedure')


class ProcedureStage(compare.WikiStage):
    @property
    def out(self):
        return OUT / self.name


def measure(phase):
    import fair_shared as env
    seeds,salt,namespace=compare.COHORTS[phase]
    stage=ProcedureStage(phase,seeds,36,3,40,salt,namespace,METHODS)
    base=compare.OUT/phase
    plan=read(base/'plan.json')
    plan['procedure']=digest((compare.OUT/'procedure.md').read_text())
    panel=read(base/'instances.json')
    assert digest(panel)==plan['panel_sha']
    lock_json(stage.out/'plan.json',plan)
    lock_json(stage.out/'instances.json',panel)
    jobs=[(f'procedure-{s}',['procedure_train.py',str(s)]) for s in seeds
          if not (ROOT/'procedure'/f'seed-{s}'/'final.json').exists()]
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(train,jobs))
    frozen=compare.freeze(stage)
    owners=defaultdict(set)
    tasks={}
    lookup={}
    for s,j,r,m in product(seeds,range(3),range(1,4),METHODS):
        skill=frozen['docs'][m][str(s)][j]
        control=any(skill==frozen['docs'][a][str(s)][j] for a in compare.BASE)
        prefix=namespace if control else 'fair-procedure-'+phase
        tag=f'{prefix}/{s}/{j}/{r}/{digest(skill)[:24]}'
        tasks[tag]=skill
        owners[tag].add(m)
        lookup[m,s,j,r]=tag
    def generate(pair):
        tag,skill=pair
        record=env.evaluate(tag,skill)
        assert record['skill']==skill and record['mode']=='sequential'
        return tag,record['sources']
    with ThreadPoolExecutor(3) as pool:
        sources=dict(pool.map(generate,tasks.items()))
    shared={}
    if (base/'scores.json').exists():
        previous=read(base/'scores.json')
        assert previous['panel_hash']==digest(panel)
        for method in compare.BASE:
            for records in previous['results'][method].values():
                for row in records:
                    assert row['sources']==sources[row['tag']]
                    shared[row['tag']]=(row['scores'],row['errors'])
    for tag,src in sources.items():
        if tag not in shared:
            shared[tag]=score_draw(src,panel,env,output=stage.out)
    results={m:defaultdict(list) for m in METHODS}
    for (m,s,j,r),tag in lookup.items():
        scores,errors=shared[tag]
        results[m][str(s)].append(dict(method=m,seed=s,slot=j,rep=r,skill_sha=digest(tasks[tag]),
                                       tag=tag,scores=scores,errors=errors,sources=sources[tag]))
    write(stage.out/'scores.json',dict(signature=frozen['signature'],panel_hash=digest(panel),results=results))
    return compare.report(stage)


if __name__=='__main__':
    first=measure('test')
    if 'procedure' in first['qualify']:
        measure('repeat')
