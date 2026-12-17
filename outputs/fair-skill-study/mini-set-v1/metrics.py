"""Numerical analysis. stdlib-only. Run with python3 metrics.py."""
from pathlib import Path
from statistics import fmean as avg
import hashlib,json,csv,itertools
OUT=Path(__file__).resolve().parent
def read(name):return json.loads((OUT/name).read_text())
def sha(name):return hashlib.sha256((OUT/name).read_bytes()).hexdigest()
def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def summarize(rows,cases):
    assert len(rows)==3 and all(len(q)==3 for q in rows)
    score=lambda j,r,i: rows[j][r]['scores'][i]
    a=range(3)
    table=[[avg(score(j,r,i) for r in a) for j in a] for i in cases]
    U=avg(map(max,table));single=max(map(avg,zip(*table)))
    fixed=[];changed=[];fixed3=[];abc=[];parts={}
    for g,f in enumerate(['tsp','cvrp','bp']):
        col=[i for i in cases if i//16==g]
        assert len(col)==len(cases)//3
        mat=[u for i,u in zip(cases,table) if i in col]
        parts[f]=avg(map(max,mat))
        fixed.append(max(map(avg,zip(*mat))))
        for r in a:
            others=[[avg(score(j,rr,i) for rr in a if rr!=r) for j in a] for i in col]
            fam=list(map(avg,zip(*others)))
            def attain(v,i):return avg(score(j,r,i) for j in a if abs(v[j]-max(v))<=1e-9)
            for i,z in zip(col,others):
                changed.append(attain(z,i))
                fixed3.append(attain(fam,i))
        for perm in itertools.permutations(a):
            abc.append(avg(max(score(k,perm[k],i) for k in a) for i in col))
    report=dict(U=U,single=single,global_gain=U-single,fixed=avg(fixed),within=U-avg(fixed),
            redraw=avg(changed)-avg(fixed3),absolute=avg(changed),fixed3=avg(fixed3),abc=avg(abc),**parts,
            invalid=sum(score(j,r,i)==-100 for j in a for r in a for i in cases))
    assert abs(U-avg(parts.values()))<1e-8 and report['within']>-1e-8
    return report
def means(values):
    return {k:avg(v[k] for v in values) for k in values[0]}
def diff(a,b):return {k:a[k]-b[k] for k in a}
def contrast(by,key,base):
    vals=[diff(by[s][key],by[s][base]) for s in by]
    def count(t):return sum(v[t]>1e-9 for v in vals),sum(abs(v[t])<=1e-9 for v in vals),sum(v[t]<-1e-9 for v in vals)
    return dict(delta=means(vals),wins_ties_losses={t:count(t) for t in ('U','within','absolute','redraw')},seed_change={s:v['U'] for s,v in zip(by,vals)})
def group(teams,bank,cases,canonical=False):
    by={}
    for s,info in teams.items():
        by[s]={};pref={}
        for arm in ['initial','final_cross','all_cross','final_max','all_max','backup','keep_best','family_guard','personal','guard_cs','native']:
            for slot,text in enumerate(info['text'].get(arm,[])):pref.setdefault(text,slot)
        for name,team in info['text'].items():
            rows=[[bank[f'{s}/{pref[t] if canonical else j}/{r}/{digest(t)[:24]}'] for r in (1,2,3)] for j,t in enumerate(team)]
            by[s][name]=summarize(rows,cases)
    overall={arm:means([v[arm] for v in by.values()]) for arm in info['text']}
    pairs=[('all_cross','final_cross'),('all_max','final_max'),('final_max','final_cross'),('all_max','all_cross'),('guard_cs','final_cross')]
    pairs.extend((k,'all_max') for k in ('backup','keep_best','family_guard','personal') if k in overall)
    pairs.extend((k,other) for k in overall for other in ('initial','native','final_cross') if k!=other)
    return dict(by_seed=by,means=overall,contrasts={k+'-'+a:contrast(by,k,a) for k,a in pairs})
def main():
    frozen=read('locked.json');raw=read('scores.json');panel=read('panels.json')
    assert digest(panel)==frozen['panel_hash'] and raw['locked']==sha('locked.json')
    assert all(sha(s)==h for s,h in frozen['code'].items())
    assert raw['order']==[c['id'] for f in ('tsp','cvrp','bp') for p in panel['cases'] for c in p if c['family']==f]
    assert set(raw['rows'])==set(frozen['readouts'])
    history=frozen['teams']
    result={k:group(history,raw['rows'],q,k=='shared_text') for k,q in
        [('both',range(48)),('part_a',[i for i in range(48) if i%16<8]),('part_b',[i for i in range(48) if i%16>=8]),('shared_text',range(48))]}
    (OUT/'results.json').write_text(json.dumps(result,indent=1,allow_nan=False))
    with (OUT/'paired.csv').open('w',encoding='utf-8-sig',newline='') as file:
        w=csv.writer(file)
        w.writerow(['scope','seed','method',*result['both']['means']['native']])
        for stage,rec in result.items():
            for s,arms in rec['by_seed'].items():
                for key,m in arms.items():w.writerow([stage,s,key,*m.values()])
    print('Name: U / within / redraw benefit / actual on 3rd / TSP / CVRP / bp / invalid count / scores A B common-text')
    for k,v in result['both']['means'].items():
        print(k,*[round(v[t],4) for t in ('U','within','redraw','absolute','tsp','cvrp','bp')],round(v['invalid']*6),*[round(result[p]['means'][k]['U'],4) for p in ('part_a','part_b','shared_text')])
    for k,c in list(result['both']['contrasts'].items())[:9]:
        print(k,'scores',round(c['delta']['U'],4),c['wins_ties_losses']['U'],'within',round(c['delta']['within'],4),'actual',round(c['delta']['absolute'],4))
if __name__=='__main__':main()
