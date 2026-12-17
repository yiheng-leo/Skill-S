"""Audit the independently frozen paper-style SkillOpt sensitivity at matched and full budget."""
import json
from pathlib import Path
from readout import ROOT, metrics, fresh_record, load, save
from shared import score_audit
def analyze():
    banks=load(ROOT/'opt-full/frozen.json')
    result={}
    for n in ('21','27'):
        docs=banks[n]['docs']
        assert len(docs)==3
        result[n]=dict(round=banks[n]['round'],frozen=metrics([score_audit(r) for r in docs]),fresh=metrics([score_audit(fresh_record(r,42)) for r in docs]))
    save(ROOT/'readout'/'opt-full-42-comparison.json',result)
    return result
if __name__=='__main__':analyze()
