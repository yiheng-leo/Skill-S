"""Recompute the 120 reference solutions and all score transformations, never execute model text."""
from analyze_rounds import read,DIR,sha,digest,families
import math
def baseline(c):
    if c['family']=='bp':
        bins=[]
        for x in c['items']:
            k=min((i for i,b in enumerate(bins) if b>=x),key=lambda i:bins[i],default=len(bins))
            if k==len(bins):bins.append(c['capacity'])
            bins[k]-=x
        return len(bins)
    coords=c['coordinates']
    load=c.get('capacity',1)
    d=c.get('demands',[0]*len(coords))
    pending=set(range(1,len(coords)))
    current=0
    length=0
    while pending:
        dist=lambda j:math.dist(coords[current],coords[j])
        nxt=min((j for j in pending if d[j]<=load),key=lambda k:(dist(k),k),default=0)
        length+=dist(nxt)
        if nxt:
            pending.remove(nxt);load-=d[nxt]
        else:
            assert current!=0
            load=c['capacity']
        current=nxt
    return length+math.dist(coords[current],coords[0])
def main():
    p=read('test-programs.json');raw=read('scores.json')['rows'];cases=read('instances.json')['cases']
    assert sha('training-inputs.json')==read('training-lock.json')['source']['instances.json']
    ref={c['id']:baseline(c) for c in cases}
    assert set(p)==set(raw)
    used=set();n=0;errors=0
    for tag,v in p.items():
        vector=[];bad=[]
        for f in families:
            c=[r for r in cases if r['family']==f]
            code=v['sources'][f]
            assert digest(code)==raw[tag]['code'][f]
            file=digest([code,c,'batch8','score-v1'])+'.json'
            used.add(file)
            for r,q in zip(read('program-scores/'+file)['rows'],c,strict=True):
                assert r['case']==q['id']
                if 'cost' in r:
                    s=100*(ref[r['case']]/r['cost']-1)
                else:
                    s=-100;bad.append(dict(case=r['case'],error=r['error']));errors+=1
                assert abs(s-r['score'])<1e-8
                vector.append(s)
                n+=1
        assert all(abs(a-b)<1e-8 for a,b in zip(vector,raw[tag]['scores'],strict=True))
        assert bad==raw[tag]['errors']
    assert used=={f.name for f in (DIR/'program-scores').glob('*.json')}
    print('PASS:',len(ref),'references,',len(used),'distinct program panels,',n,'scores including',errors,'failures before sharing across methods.')
if __name__=='__main__':main()
