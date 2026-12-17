"""Summarize experiment progress without printing prompts, source, or credentials."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import mean
ROOT=Path(__file__).resolve().parents[2] / 'runs/smoke-compare'

def rows(path):
    if not path.exists():return []
    records=[]
    for line in path.read_text().splitlines():
        try:records.append(json.loads(line))
        except json.JSONDecodeError:pass
    return records

def summary():
    calls=rows(ROOT/'usage.jsonl');steps=rows(ROOT/'milestones.jsonl')
    cpu=rows(ROOT/'host_samples.jsonl')
    newest=steps[-1]['repeat'] if steps else 'repeat-1'
    base=ROOT/newest
    counts=Counter(r['arm'] for r in calls)
    trials=Counter()
    for f in (base/'native').glob('history-*/training/*/**/trials/*.json'):
        try:trials[json.loads(f.read_text())['kind']]+=1
        except (OSError,json.JSONDecodeError):pass
    print(json.dumps({'step':steps[-1] if steps else None,'model_calls':counts,
       'latest_call':calls[-1]['at'] if calls else None,'skill_train_drafts_scored':len(list((base/'skills'/'members').glob('*/*/*/turn-*-score.json'))),
       'skill_candidates_completed':len(list((base/'skills'/'members').glob('*/member.json'))),
       'native_training_submissions':trials['candidate']+trials['rejected'],
       'native_episodes_completed':len(list((base/'native').glob('history-*/training/*/complete/summary.json'))),
       'whole_mac_recent_cpu_busy_percent':round(mean(x['cpu_busy_percent'] for x in cpu[-8:]),1) if cpu else None}))
if __name__=='__main__':summary()
