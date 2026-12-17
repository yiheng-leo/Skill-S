"""Summarize paired improvements relative to the frozen pairing skill B."""
import csv, statistics
from collections import defaultdict
from pathlib import Path
root=Path(__file__).resolve().parent
groups=defaultdict(list)
with (root/'scores.csv').open() as f:
    for r in csv.DictReader(f):
        groups[r['group']].append(r)
for g,rows in groups.items():
    valid=[r for r in rows if r['D']]
    if valid: print(g,len(valid),sum(float(r['D'])<float(r['B'])-1e-9 for r in valid),statistics.mean(100*(float(r['D'])/float(r['B'])-1) for r in valid))
