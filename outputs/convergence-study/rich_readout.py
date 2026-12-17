import time
from concurrent.futures import ThreadPoolExecutor
from readout import ROOT,load
from repeat_text import check
while not (ROOT/'open-audit.flag').exists():time.sleep(8)
if (ROOT/'rich-freeze.json').exists():
    rows=load(ROOT/'rich-freeze.json')
    with ThreadPoolExecutor(3) as ex:list(ex.map(check,[('Skill-S-rich',s,r) for s,r in rows.items()]))
