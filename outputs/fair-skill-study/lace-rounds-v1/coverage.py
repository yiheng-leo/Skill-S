"""Descriptive diagnostics only. Run after analyze_rounds.py. No network or model execution."""
import itertools, json, csv
from analyze_rounds import read,avg,DIR,names,families
from verify_offline import training_scores
def case_example():
    data=[]
    for seed,arm,i in [(802,'LR',3),(801,'SYN',6)]:
        h=read(f'history/{seed}/{arm}/g5.json')
        m=h['members']
        rows=[training_scores(m[k])[1::3] for k in (0,1,2,i)]
        assert all(abs(a-b)<1e-8 for row in rows for a,b in row)
        base=list(map(max,zip(*[[a for a,b in r] for r in rows[:3]])))
        new=[a for a,b in rows[3]]
        wins=[i+1 for i,(u,v) in enumerate(zip(base,new)) if v>u+1e-8]
        data.append(dict(seed=seed,arm=arm,id=m[i]['id'],operator=m[i]['operator'],base=base,new=new,
            wins=wins,design_a=avg(a for a,b in rows[0][:28]),design_new=avg(new[:28]),
            design_base=avg(base[:28]),design_added=avg(max(a,b) for a,b in zip(base[:28],new[:28])),
            selection_base=avg(base[28:]),selection_added=avg(max(a,b) for a,b in zip(base[28:],new[28:]))))
    for field in ('base','new','wins'):assert data[0][field]==data[1][field]
    return data
def main():
    d=read('results.json');p=read('frozen.json')['teams'];raw=read('scores.json')['rows']
    def matrix(s,arm):
        return [[avg(v) for v in zip(*(raw[t]['scores'] for t in row))] for row in p[s]['tags'][arm]]
    fields=['score','fixed','gain','over_two','tied','strictly_positive','negative','same_as_starters','better_than_starters','worse_than_starters']
    allrows={}
    for s in p:
        allrows[s]={}
        for arm in names:
            allrows[s][arm]={}
            for j,f in enumerate(families):
                indices=list(range(j*40,(j+1)*40))
                mat=[[q[i] for i in indices] for q in matrix(s,arm)]
                winner=list(map(max,zip(*mat)))
                starter=[max(v[i] for v in matrix(s,'initial')) for i in indices]
                two=max(avg(map(max,zip(*y))) for y in itertools.combinations(mat,2))
                one=max(map(avg,mat))
                y=dict(score=avg(winner),fixed=one,gain=avg(winner)-one,over_two=avg(winner)-two,
                    tied=sum(max(q)-min(q)<1.e-8 for q in zip(*mat)),
                    strictly_positive=sum(v>1e-8 for v in winner),negative=sum(v< -1e-8 for v in winner),
                    same_as_starters=sum(abs(a-b)<1e-8 for a,b in zip(winner,starter)),
                    better_than_starters=sum(a>b+1e-8 for a,b in zip(winner,starter)),
                    worse_than_starters=sum(a<b-1e-8 for a,b in zip(winner,starter)))
                assert abs(d['by_seed'][s][arm][f]-y['score'])<1.e-8
                assert y['over_two']>=-1.e-8
                allrows[s][arm][f]=y
            assert abs(avg(y['gain'] for y in allrows[s][arm].values())-d['by_seed'][s][arm]['within'])<1.e-8
    means={a:{f:{k:avg(q[a][f][k] for q in allrows.values()) for k in fields} for f in families} for a in names}
    exam=case_example()
    tag=p['802']['ids']['LR'].index('s04')
    new=matrix('802','LR')[tag][40:80]
    starter=list(map(max,zip(*(v[40:80] for v in matrix('802','initial')))))
    w=[v-u for u,v in zip(starter,new)]
    test=dict(wins=sum(v>1e-8 for v in w),losses=sum(v<-1e-8 for v in w),gain_if_added=avg(max(0,v) for v in w),
              starter_best=avg(starter),s04=avg(new),diff=w)
    report=dict(means=means,by_seed=allrows,example=exam,s04_test=test)
    (DIR/'coverage.json').write_text(json.dumps(report,indent=1))
    with (DIR/'family-breakdown.csv').open('w',encoding='utf-8-sig',newline='') as o:
        writer=csv.writer(o);writer.writerow(['seed','arm','family']+fields)
        for s,methods in allrows.items():
            for arm,each in methods.items():
                for f,y in each.items():writer.writerow([s,arm,f]+[y[k] for k in fields])
    for a in names:
        print(a, 'gains / over two / all tied', ' '.join('/'.join('%.4f'%means[a][f][k] for k in ('gain','over_two','tied')) for f in families))
    print('802 LR s04', {k:round(v,4) for k,v in test.items() if k!='diff'})
if __name__=='__main__':main()
