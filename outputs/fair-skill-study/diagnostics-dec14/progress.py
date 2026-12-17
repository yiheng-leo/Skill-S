"""Generate one compact status page directly from the checkpoints, without calling any model."""
from pathlib import Path
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
import json,os,shutil,sys,time,fcntl
D=Path(__file__).resolve().parent
o=D/'outer'
H=ZoneInfo('Asia/Hong_Kong')
def load(p):return json.loads(p.read_text())
def busy(name):
    p=D/(name+'.lock')
    if p.exists():
        with p.open('r') as f:
            try:fcntl.flock(f,fcntl.LOCK_SH|fcntl.LOCK_NB)
            except BlockingIOError:return True
    return False
def state(done,running):return 'Complete' if done else ('In progress' if running else 'Pending')
def snapshot():
    if shutil.disk_usage(D).free<40.25*2**30 or (D/'STOP').exists():return False
    rows=(D/'usage.jsonl').read_bytes().splitlines(keepends=True)
    entries=[json.loads(x)for x in rows if x.endswith(b'\n')]
    c=Counter(x['path'].split('/')[1]for x in entries)
    tokens=sum(x['input_tokens']+x['output_tokens']for x in entries)
    now=datetime.now(H).strftime('%d %b %Y, %H:%M HKT')
    last=datetime.fromisoformat(entries[-1]['at']).astimezone(H).strftime('%H:%M:%S HKT')
    active={k:busy(k)for k in ['pilot','clarity','words','examples','outer','trained20','revision-context','parent','learned']}
    tests=[('P0','Why did the curve look flat? Compare 1, 2, 5, 10 and 20 drafts.','pilot',1800,'inner-done.json'),
           ('P0','Change one sentence. Keep draft 1 fixed, then test longer runs.','words',690,'words/finished.json'),
           ('P1','Repeat the original and clearer skill on the same 24 seed pairs.','clarify',288,'clarify-result.json'),
           ('P1','Check whether worked examples prevent bin packing errors.','examples',192,'examples/summary.json')]
    lines=['# Skill-S  ·  Meeting follow-up',f'Updated {now}. Last model receipt at {last}. Reopen this file for a new snapshot.','',
       '## 1. How reliable is one skill evaluation?', '',
       'The evaluator replayed 18 saved programs. All 720 scores matched, including failures. The checks below ask what changes when the agent **writes fresh code**.',
       '','| Step | Check | Returned model calls | Status |','|---|---|---:|---|']
    for step,ex,k,n,p in tests:
        lines += [f"| {step} | {ex} | {c[k]:,} / {n:,} | {state((D/p).exists(),active['clarity' if k=='clarify' else k])} |"]
    more=[('Extend the final skills to H10','depth','learned','learned/result.json',1296),
          ('Give the agent the best draft instead of the last one','parent','parent','best-parent/result.json',load(D/'best-parent'/'result.json')['new_calls']),
          ('Extend trained Skill-S to H20, then replay every draft','trained20','trained20','trained20/result.json',810),
          ('Can a clearer task or an earlier good draft help the agent recover?','context','revision-context','revision-context/finished.json',480)]
    for name,k,job,p,n in more:
        status=state((D/p).is_file(),active[job])
        if c[k]==n and status=='In progress':status='Checking scores locally'
        lines.append(f'| Inner | {name} | {c[k]:,} / {n:,} | {status} |')
    lines+=['','Each extra draft is one model call. Identical responses reused in the comparison of parent drafts do not count as new model calls.']
    if (D/'decision-clarity.json').exists():
        v=load(D/'decision-clarity.json')
        lines+=['','For each problem, how many of the 24 programs made **all the intended decisions** on 12 cases?','']
        for f,name in [('tsp','TSP'),('cvrp','CVRP'),('bp','Bin packing')]:
            a,b=[v[f+'-'+s]['counts']['match']for s in ('old','clear')]
            lines.append(f'- **{name}** went from {a}/24 to {b}/24 when we clarified the instructions.')
    lines+=['','## 2. Are the training comparisons fair?','',
      'All methods in each comparison use the same starting text, the same cases and the same three seed IDs. A completed training run saves the final skill texts. Fresh evaluations then measure those texts on 120 cases for that seed.',
      '','| Step | Comparison | Training runs saved | Evaluated on new cases |','|---|---|---:|---:|']
    for label,step,desc,n in [('simple-36-3','P2','One simple starter, 36 opportunities, four methods',12),
         ('simple-36-1','P2','Use all 36 on one chain for each baseline',9),('simple-72-3','P3','Double the budget to 72, four methods',12),
         ('minimal-36-3','P4','Minimal starter, Skill-S and SkillOpt',6),('A-strict-36-3','P4','Detailed starter, Skill-S and SkillOpt',6)]:
        a,b=[len(list((o/sub).glob('*-'+label+'-*.json')))for sub in ['frozen','scores']]
        lines+=[f'| {step} | {desc} | {a} / {n} | {b} / {n} |']
    lines+=['','The table excludes nine unchanged starter checks. A zero in the training column means no full run has been saved yet. Each run consists of many proposals. The final comparison uses all scheduled seeds.','',
            '### Latest completed Skill-S generation per starter','']
    for start in ('simple','minimal','A-strict'):
        r=[]
        for s in range(91501,91504):
            gens=[int(p.stem[1:]) for p in (o/'runs'/str(s)/start/'set').glob('g*.json')]
            if gens:r.append(f'seed {s} at generation {max(gens)}')
        if r:lines+=['- **'+start+'** · '+', '.join(r)]
    lines+=['','Generation 0 builds the initial set. Generation 5 reaches 36 evaluations. Generation 11 reaches 72.','',
            f'**Recorded usage** · {len(entries):,} successful model calls and {tokens:,} tokens for this study. Includes training, diagnostics and new evaluations. A shared response counts only once.',
            '',f'**Storage** · {shutil.disk_usage(D).free/2**30:.1f} GiB available. New requests pause if resources are under pressure.']
    if not active['outer'] and not (o/'finished-A-strict-36-3.json').exists():lines+=['','**Check outer.log.** The outer runner has no active lock and at least one batch is pending.']
    p=D/'progress.md';tmp=p.with_suffix('.part')
    tmp.write_text('\n'.join(lines)+'\n');tmp.replace(p)
    return any(active.values())
if __name__=='__main__':
    if '--watch' in sys.argv:
        try:
            while snapshot():time.sleep(120)
        except KeyboardInterrupt:pass
    else:snapshot()

