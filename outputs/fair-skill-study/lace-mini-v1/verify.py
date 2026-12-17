"""Check both pilots from saved scores. Standard library only, no model calls. Does not regenerate code."""
from pathlib import Path
import json,hashlib,statistics as st,itertools
from math import isclose
ROOT=Path(__file__).resolve().parent
mini=ROOT.parent/'mini-set-v1'
def load(d,name):return json.loads((d/name).read_text())
def sha(file):return hashlib.sha256(file.read_bytes()).hexdigest()
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def check(panel,stored,cases):
    assert len(panel)==len(set(v['id'] for v in panel))==48
    assert [v['family'] for v in panel]==['tsp']*16+['cvrp']*16+['bp']*16
    assert [v['id'] for v in panel]==stored['order']
    def fp(v):
        fields={'tsp':['coordinates'],'cvrp':['depot','coordinates','demands','capacity'],'bp':['capacity','items']}
        return digest([v['family']]+[v[k] for k in fields[v['family']]])
    saved=set(map(fp,panel))
    assert len(saved)==48 and not cases&saved
    cases.update(saved)
def verify(rows,want):
    assert len(rows)==3 and all(len(q) in (2,3) for q in rows)
    matrix=[[st.fmean(r['scores'][i] for r in q) for i in range(48)] for q in rows]
    percase=list(map(max,zip(*matrix)))
    u=st.fmean(percase)
    best=st.fmean(max(st.fmean(v[j:j+16]) for v in matrix) for j in (0,16,32))
    assert abs(u-want['U'])<1.e-8 and abs((u-best)-want['within'])<1.e-8
    for j,f in enumerate(['tsp','cvrp','bp']):
        assert abs(st.fmean(percase[16*j:16*(j+1)])-want[f])<1e-8
    if len(rows[0])==3 and 'absolute' in want:
        exact=[];fixed=[]
        for i in range(48):
            block=range(i//16*16,i//16*16+16)
            for held in range(3):
                def score(j,k):return st.fmean(r['scores'][k] for a,r in enumerate(rows[j]) if a!=held)
                def value(rule):
                    a=[rule(j) for j in range(3)]
                    return st.fmean(rows[j][held]['scores'][i] for j,v in enumerate(a) if abs(v-max(a))<1.e-9)
                exact.append(value(lambda j:score(j,i)))
                fixed.append(value(lambda j:st.fmean(score(j,k) for k in block)))
        assert abs(st.fmean(exact)-want['absolute'])<1e-8 and abs(st.fmean(exact)-st.fmean(fixed)-want['redraw'])<1e-8
def main():
    cases=set()
    a=load(mini,'locked.json');v=load(mini,'scores.json')
    assert sha(mini/'locked.json')==v['locked']
    assert all(sha(mini/k)==z for k,z in a['code'].items())
    p=load(mini,'panels.json')
    assert digest(p)==a['panel_hash']
    check([i for f in ('tsp','cvrp','bp') for half in p['cases'] for i in half if i['family']==f],v,cases)
    prev=load(mini,'results.json')['both']
    g=load(ROOT,'guard-transfer.json')['same_slot'];grows=load(ROOT,'guard-transfer-scores.json')
    count=0;cache=set()
    for s,q in a['teams'].items():
        for k,texts in q['text'].items():
            names=[[f'{s}/{j}/{r}/{digest(t)[:24]}' for r in (1,2,3)] for j,t in enumerate(texts)]
            verify([[v['rows'][t] for t in team] for team in names],prev['by_seed'][s][k]);count+=1
            if k in g['by_seed'][s]:
                def alias(t):return ('fair-confirm-readout/' if a['readouts'][t]=='cached' else 'mini-set-v1/')+t
                verify([[grows[alias(t)] for t in team] for team in names],g['by_seed'][s][k]);count+=1
    p=load(ROOT,'frozen.json');data=load(ROOT,'scores.json')
    assert sha(ROOT/'frozen.json')==data['lock'] and sha(ROOT/'plan.json')==p['prior']
    assert all(sha(ROOT/k)==z for k,z in p['files'].items())
    assert digest(load(ROOT,'panels.json'))==p['panel']
    check(load(ROOT,'panels.json')['cases'],data,cases)
    test=load(ROOT,'results.json')
    for fresh in (True,False):
        row=test['fresh_both' if fresh else 'frozen_both']
        for s,q in p['teams'].items():
            for k,want in row['by_seed'][s].items():
                def tags(i):return p['jobs'][s+'/'+digest(q['texts'][i])[:24]] if fresh else q['train'][i]
                raw=tuple(tuple(tags(i)) for i in q['arms'][k])
                key=(raw,tuple(want.values()))
                if key not in cache:
                    verify([[data['rows'][t] for t in names] for names in raw],want);cache.add(key)
                count+=1
            if fresh:
                for k,old in [('original','final_cross'),('native','native'),('initial','initial')]:
                    assert abs(row['by_seed'][s][k]['U']-g['by_seed'][s][old]['U'])<1.e-8
        for k,z in row['means'].items():
            assert all(abs(st.fmean(v[k][j] for v in row['by_seed'].values())-val)<1.e-8 for j,val in z.items())
        for op in ['LR','RR','CC','SYN','DI']:
            combs=[k for k in row['means'] if k.startswith('mix_')]
            if len(combs)==10:
                yes=[k for k in combs if op in k.split('_')]
                no=[k for k in combs if k not in yes]
                diff=st.fmean(row['means'][k]['U'] for k in yes)-st.fmean(row['means'][k]['U'] for k in no)
                assert len(yes)==6 and len(no)==4 and abs(diff-row['contrasts']['inc_'+op]['mean']['U'])<1e-8
    assert len(cases)==96
    print('OK',count,'portfolio/seed/setting rows, two independent sets of inputs, 96 distinct cases. Training runs reused.')
if __name__=='__main__':main()
