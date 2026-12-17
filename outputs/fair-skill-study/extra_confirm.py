"""Prewritten audit for the two fresh panels. No generations and no interim outcomes."""
from collections import defaultdict
from pathlib import Path
import numpy as np
from statistics import fmean
import fcntl,sys,hashlib
from assess import ROOT, read, write, digest, FAMILIES
from measure_round import transform
import neutral_stats as st
OUT=ROOT/'confirm-study'
def load_design(m,s,docs,block,test):
    if m=='initial':
        members=[read(ROOT/f'records/fair-forward-common/{s}/initial/{j}.json') for j in range(3)]
    elif m=='native':
        members=[read(OUT/f'seed-{s}/chain-{j}/final.json') for j in range(3)]
    else:
        pool=read(OUT/f'seed-{s}/set/state.json')
        by_id={x['id']:x for x in pool['members']}
        cand=[by_id[k] for k in pool['rounds'][-2]['retained']]+pool['members'][-3:]
        members=[next(x for x in cand if x['skill']==text) for text in docs]
    assert docs==[x['skill'] for x in members]
    z=np.array([x['selection'] for x in members])
    assert z.shape==(3,36)
    family=[]
    for j,f in enumerate(FAMILIES):
        k=int(z[:,j::3].mean(-1).argmax())
        family.append(dict(family=f,slot=k,score=float(test[k,:,j*40:j*40+40].mean())))
    return dict(per_family=family,early=fmean(v['score'] for v in family))
def collect(old=False):
    st.BLOCKS=('301','401') if old else ('701','801')
    st.SEEDS=tuple(str(int(b)+j) for b in st.BLOCKS for j in range(3))
    assert tuple(st.METHODS)==('initial','native','skills','individual')
    root=ROOT/'neutral-study' if old else OUT
    lock=read(root/'locked.json')
    if not old:
        for f,h in lock['files'].items():assert hashlib.sha256((ROOT/f).read_bytes()).hexdigest()==h
    x=np.zeros((4,6,3,3,120));strata=[];early=defaultdict(dict);hashes={}
    for z,block in enumerate(st.BLOCKS):
        p=root/('cohort-'+block)
        f=read(p/'frozen.json');bank=read(p/'scores.json')
        panel=read(p/'instances.json')
        assert f['signature']==bank['signature'] and digest(panel)==bank['panel_hash']
        if not old:assert digest([f['plan'],f['docs']])==f['signature'] and digest(panel)==lock['panels'][p.name]
        hashes[block]=dict(frozen=digest(f),scores=digest(bank))
        groups=defaultdict(list)
        for i,c in enumerate(panel):
            assert c['family']==FAMILIES[i//40]
            groups[c['family'],c['group'],c['size']].append(i)
        g=np.array(list(groups.values()));assert g.shape==(12,10)
        strata.append(g)
        for i,label in enumerate(st.METHODS):
            m='set' if label=='skills' and not old else label
            for j in range(3):
                s=str(int(block)+j)
                docs=f['docs'][m][s];rows=bank['results'][m][s]
                assert all(digest(docs[r['slot']])==r['skill_sha'] and str(r['seed'])==s for r in rows)
                t=transform(rows);x[i,z*3+j]=t
                if not old:early[m][s]=load_design(m,s,docs,block,t)
    return x,np.stack(strata),hashes,early
def run(old):
    x,groups,hashes,early=collect(old)
    points=st.summarize(x.mean(axis=3))
    with (ROOT/'locks/cpu').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        report=st.analyze(x,points,groups,hashes,draws=120 if old else 10000)
    if old:
        prev=read(ROOT/'neutral-study/statistics.json')
        for m in st.METHODS:
            for k in st.NAMES:
                assert abs(report['methods'][m][k]['mean']-prev['methods'][m][k]['mean'])<1e-9
        assert report['gates']['blocks']==prev['gates']['blocks']
        print('Historical dry check matched 32 metrics and both gates.')
        return
    report['notes']=report['notes'][:-1]+['skills means set. Forecast picks by stored training selection means only.']
    report['early']=early
    primary=read(OUT/'comparison.json')
    for m,z in primary['means'].items():
        r=report['methods']['skills' if m=='set' else m]
        for a,b in [('set','set'),('gain','gain'),('within','within_family_gain'),('worst','worst_fifth')]:
            assert abs(z[a]-r[b]['mean'])<1e-9
        print(m,'early',fmean(t['early'] for t in early[m].values()))
    flags={}
    for b in st.BLOCKS:
        ids=[str(int(b)+j) for j in range(3)]
        def mean(m):return fmean(primary['by_seed'][m][k]['redraw'] for k in ids)
        flags[b]=dict(value=mean('set'),control=mean('native'),pass_redraw=mean('set')>max(0,mean('native')))
    report['gates']['stronger_redraw']=flags
    write(OUT/'stats.json',report)
    print(report['gates']['blocks'],flags)
if __name__=='__main__':run('--test' in sys.argv)
