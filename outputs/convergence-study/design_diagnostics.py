"""Summarize training responses and paired inner drafts. Never open test scores."""
import argparse
import ast
import csv
import json
import os
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parent
FAMILIES=('tsp','cvrp','bp')
FLOOR=-100.
def phase(tag):
    parts=tag.split('/')
    if parts[0]=='readout':return None
    if parts[0]=='discovery' or (parts[0]=='skills' and parts[1].startswith('17-')) or (parts[0]=='initial' and parts[1]=='17'):
        return 'discovery'
    return {'initial':'shared initial','skills':'Skill-S','skillopt':'SkillOpt','fixed':'fixed text'}.get(parts[0],parts[0])
def structure(source):
    try: return ast.dump(ast.parse(source),include_attributes=False)
    except (ValueError,SyntaxError,RecursionError): return None
def same(a,b):return abs(a-b)<1e-8
def table(path,rows):
    if not rows:return
    tmp=path.with_suffix('.tmp')
    with tmp.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    os.replace(tmp,path)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'development-diagnostics')
    options=parser.parse_args();d=options.output;d.mkdir(exist_ok=True,parents=True)
    with (ROOT/'instances.json').open() as f: maps=json.load(f)['design']
    by_case=defaultdict(list);groups=defaultdict(list);errors=Counter()
    for p in sorted((ROOT/'records').rglob('*.json')):
        r=json.loads(p.read_text())
        arm=phase(r['tag'])
        if arm is None:continue
        for j,f in enumerate(FAMILIES):
            t=r['trials'][f]
            if len(t)!=2:continue
            a,b=t;x=a['design'];y=b['design']
            ax,bx=structure(a['source']),structure(b['source'])
            case_ids=[m['id'] for m in maps[j::3]]
            valid1=int(all(v>FLOOR for v in x));valid2=int(all(v>FLOOR for v in y))
            p1,p2=(ROOT/'calls'/r['tag']/'inner'/f/(str(n)+'.json') for n in (1,2))
            finishes=[json.loads(pp.read_text())['completion']['choices'][0]['finish_reason'] for pp in (p1,p2)]
            gain=st.mean(y)-st.mean(x)
            view=dict(tag=r['tag'],family=f,arm=arm,mode=r['mode'],valid1=valid1,valid2=valid2,selected=r['selected'][f],
                      text_identical=int(a['source']==b['source']),ast_identical=int(ax is not None and ax==bx),
                      score_vectors_identical=int(all(same(u,v) for u,v in zip(x,y))),
                      mean_gain=round(gain,5),gain_positive=int(gain>1e-8),
                      retained_invalid_selection_cases=sum(v==FLOOR for v in r['selection'][j::3]),
                      truncated1=int(finishes[0]=='length'),truncated2=int(finishes[1]=='length'))
            groups[arm,f].append(view)
            for id,v1,v2 in zip(case_ids,x,y):
                by_case[arm,id].append((v1,v2))
            for row in (a,b):
                if row['error']:errors[(arm,f,row['error'][:220])]+=1
    records=[v for values in groups.values() for v in values]
    table(d/'draft-pairs.csv',records)
    aggr=[]
    for (arm,f),vals in sorted(groups.items()):
        both=[v for v in vals if v['valid1'] and v['valid2']]
        aggr.append(dict(arm=arm,family=f,pairs=len(vals),invalid_drafts=sum(2-x['valid1']-x['valid2'] for x in vals),
                         both_runs_valid=len(both),both_failed=sum(not x['valid1'] and not x['valid2'] for x in vals),
                         truncated_drafts=sum(x['truncated1']+x['truncated2'] for x in vals),
                         selected_invalid_selection_cases=sum(x['retained_invalid_selection_cases'] for x in vals),
                         exact_code_duplicates=sum(v['text_identical'] for v in both),
                         ast_duplicates=sum(v['ast_identical'] for v in both),
                         identical_costs_on_eight_cases=sum(v['score_vectors_identical'] for v in both),
                         draft2_better_on_average=sum(v['gain_positive'] for v in both),
                         avg_gain_valid_pairs=round(st.mean(v['mean_gain'] for v in both),3) if both else None))
    table(d/'by-family.csv',aggr)
    cases=[]
    for (arm,i),vs in sorted(by_case.items()):
        paired=[(x,y) for x,y in vs if min(x,y)>FLOOR]
        cases.append(dict(arm=arm,case=i,total_pairs=len(vs),valid_pairs=len(paired),
                          valid_draft2_better=sum(b>a+1e-8 for a,b in paired),
                          valid_tied=sum(same(a,b) for a,b in paired),
                          mean_valid_diff=round(st.mean(b-a for a,b in paired),3) if paired else None))
    table(d/'by-case.csv',cases)
    table(d/'failure-reasons.csv',[dict(arm=arm,family=f,error=e,failed_drafts=n) for (arm,f,e),n in errors.most_common()])
    both=[v for v in records if v['valid1'] and v['valid2']]
    print(json.dumps(dict(pairs=len(records),failed_drafts=sum(2-r['valid1']-r['valid2'] for r in records),both_valid=len(both),same_vector=sum(r['score_vectors_identical'] for r in both),identical_text=sum(r['text_identical'] for r in both),second_improves=sum(r['gain_positive'] for r in both),failure_examples=errors.most_common(3)),indent=1))
if __name__=='__main__':main()
