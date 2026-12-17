"""A compute-matched control with frozen text and freshly generated code."""
import json
import statistics as st
from pathlib import Path
from shared import evaluate
from concurrent.futures import ThreadPoolExecutor

ROOT=Path(__file__).resolve().parent
def write(path,obj):
    path.parent.mkdir(exist_ok=True,parents=True)
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,indent=1));tmp.replace(path)
def run(seed):
    starters=json.loads((ROOT/'starters.json').read_text())
    rows=[]; winners=[None]*3
    for step in range(7):
        for i,skill in enumerate(starters):
            tag=f'initial/{seed}/{i}' if not step else f'fixed/{seed}/{step}/{i}'
            result=evaluate(tag,skill)
            if winners[i] is None or st.mean(result['selection'])>st.mean(winners[i]['selection']):
                winners[i]=dict(**{k:result[k] for k in ('design','selection','sources')},skill=skill,tag=tag)
            rows.append(dict(step=step,slot=i,tag=tag,selection=result['selection'],retained=dict(winners[i])))
            write(ROOT/'control'/f'{seed}.json',rows)
if __name__=='__main__':
    with ThreadPoolExecutor(3) as ex:list(ex.map(run,(42,43,44)))
