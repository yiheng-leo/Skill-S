"""Keep one-shot results; separately fix the scope of unvisited_set and rescore D."""
from run import *
p=ROOT/'frozen/D.py'
s=p.read_text()
s=s.replace('        unvisited_set = set(unvisited)\n','').replace('    plan_order, plan_boundaries = _plan_cache[instance_key]','    unvisited_set = set(unvisited)\n    plan_order, plan_boundaries = _plan_cache[instance_key]')
(ROOT/'frozen/D-fixed.py').write_text(s)
import run
run.IDS=['D-fixed']
original=(ROOT/'scores.csv').read_text()
(ROOT/'scores-first-response.csv').write_text(original)
run.score()
from io import StringIO
repaired={r['id']:r['D-fixed'] for r in csv.DictReader((ROOT/'scores.csv').open())}
rows=list(csv.DictReader(StringIO(original)))
for r in rows:r['D']=repaired[r['id']]
with (ROOT/'scores.csv').open('w') as stream:
    writer=csv.DictWriter(stream,fieldnames=rows[0]);writer.writeheader();writer.writerows(rows)
