"""Resume repetition 2 with one authorized exception documented before scoring the skill."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

from run_independent_repeat import ROOT, run, matched_search
from skill_s.experiment import save
from skill_s.backends import strip_fence

SLOT = ROOT/'repeat-2/skills/members/g002-s002'
CHOSEN = SLOT/'proposal-retry-1.json'
DIGEST = '08921c1eff21ff1d31536e2aa7183267325df55fa366dccd784fba0cc7c896ec'
RECORD = SLOT.parents[2]/'accepted-source-proposal.json'
REPAIR_INSTRUCTION = ('\nThe previous response did not satisfy the required format. '
                      'Write a fresh document using only the two requested tasks and four headings.')
original_propose = matched_search._propose

def accepted_text():
    data = json.loads(CHOSEN.read_text())
    raw = data['completion']['choices'][0]['message']['content']
    if sha256(raw.encode()).hexdigest() != DIGEST or raw.count('bin-feasibility') != 2:
        raise ValueError('Previously reviewed document changed')
    text = strip_fence(raw)
    if matched_search._eligible_skill(text) or not matched_search._eligible_skill(text.replace('bin-feasibility','capacity-feasibility')):
        raise ValueError('Expected the two reviewed word matches to be the sole rejection reason')
    return text

def reviewed_propose(client, path, prompt):
    if path.resolve() != SLOT:
        return original_propose(client,path,prompt)
    data = json.loads(CHOSEN.read_text())
    if data['request']['messages'][-1]['content'] != prompt + REPAIR_INSTRUCTION:
        raise ValueError('Candidate parent or source prompt changed')
    return accepted_text()

def record():
    accepted_text()
    row = {'candidate':'g002-s002','repeat':'repeat-2','decision':'accept_unchanged_first_saved_routing_only_retry',
           'sha256':DIGEST,'response':str(CHOSEN.relative_to(ROOT)),'requested_extra_model_calls':0,
           'held_out_evaluations_before_decision':0,
           'why':'User accepted the CVRP wording. Both instances of bin-feasibility describe truck load and remaining vehicle capacity. The text has all four required headings and only TSP/CVRP instructions. The initial response with an explicit bin-packing analogy was not selected. All five already incurred requests count in usage.',
           'scope':'This one candidate only. The original validator and budgets apply elsewhere.',
           'analysis':'Report the original-rule results for the other unaffected repetitions alongside the all-repetition sensitivity result.'}
    if RECORD.exists():
        if json.loads(RECORD.read_text())!=row: raise ValueError('Different exception already registered')
    else:
        save(RECORD,row)
    return row

if __name__=='__main__':
    record()
    if '--register-only' in sys.argv: sys.exit(0)
    if '--after-repeat-3' in sys.argv:
        while not (ROOT/'repeat-3/complete.json').exists(): time.sleep(30)
    for attempt in range(9):
        try:
            with patch.object(matched_search,'_propose',reviewed_propose):
                run('repeat-2')
            break
        except RuntimeError as exc:
            if 'CityU service retries exhausted' not in str(exc) or attempt == 8: raise
            print('Saved the partial repetition; retrying the transient CityU error.',flush=True)
            time.sleep(60)
