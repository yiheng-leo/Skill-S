"""Verify training records without the need for provider access."""
from native20 import Router,nb,pos
from account import *
from types import SimpleNamespace
import hashlib
def revision_audit():
    raw=read(ROOT/'capacity-resume.json')
    state=read(ROOT/'h20-operations.json')
    assert all(sha(ROOT/k)==v for k,v in state['files'].items())
    for phase in [raw,state['calls']]:
        for a,r in phase.items():
            s=Study(SEEDS[0],a)
            v=list(s.db.conn().execute('select path,sig from api where at<=? order by path',(r['at'],)))
            assert len(v)==r['n'] and hashlib.sha256(json.dumps(v).encode()).hexdigest()==r['hash']
def inspect_slot(s,slot,final=False):
    folder=s.p/'opt'/str(slot)
    native=folder/'native'
    adapter=Router.__new__(Router)
    adapter.book={};adapter.s=s
    tags={}
    counts=Counter()
    for path in (folder/'members').glob('*.json'):
        doc=read(path)
        adapter.book[doc['skill']]=doc
        if doc.get('over',False):
            counts['oversize']+=1
            continue
        tag=doc['cache_tag']
        assert pos(doc['stage'],slot)==int(tag.split('/')[2]),(slot,doc['stage'],tag)
        assert tag not in tags
        assert digest(doc['skill'])[:24]==tag.split('/')[-1]
        assert s.get(tag)['skill']==doc['skill']
        tags[tag]=doc['stage']
    counts['implementations']=len(tags)
    hp=native/'history.json'
    if not hp.exists():return counts
    rows_=read(hp)
    for i,row in enumerate(rows_,1):
        assert row['step']==i and row['epoch']==(i+1)//2
        assert row['rollout_n']==28
        folder=native/'steps'/f'step_{i:04d}'
        counts['steps']+=1
        p=folder/'candidate_skill.md'
        if not p.exists():continue
        cand=adapter.lookup(p.read_text())
        gate=row.get('candidate_gate_score')
        if cand is None and gate is None: continue
        assert cand is not None,(i,slot,gate)
        score=fmean((v+100)/10000 for v in cand['selection'])
        assert row['gate_metric']=='soft'
        if gate is not None:assert abs(score-gate)<1e-9,(i,slot,score,gate)
        counts['verified_gates']+=int(gate is not None)
        counts['acceptances']+=row['action'].startswith('accept')
    if final:
        folder=s.p/'opt'/str(slot)
        export=read(max(folder.glob('e???.json')))
        assert export['epochs']*2==len(rows_)
        proposed={r['proposed_tag']for r in export['history']if r['proposed_tag']and r['proposed_tag'].startswith('impl/')}
        assert proposed==set(tags),(s.seed,s.start,slot,len(proposed),len(tags),list(set(tags)-proposed)[:4])
        for r in export['history']:
            assert r['selection']==s.get(r['tag'])['selection']
    return counts
def verify(s,final=False):
    totals=sum((inspect_slot(s,j,final)for j in range(3)),Counter())
    complete=len(list((s.p/'set').glob('g???.json')))
    if complete:
        t=cost_series(s,'set',complete)
        assert len(t)==complete
    if final:
        hh=s.db.conn()
        expect=set()
        for k in METHODS:
            ck=sorted((s.p/'checkpoints').glob(k+'-*.json'))
            for c_ in ck:
                doc=read(c_)
                expect.update(x for x in doc['tags']if x and x.startswith('impl/'))
        expect.update(read(s.p/'freeze.json')['jobs'])
        present={tag for tag, in hh.execute("select tag from roll")}
        assert expect==present,(len(expect),len(present),list(present-expect)[:2])
        assert hh.execute("select count(*)from api where kind='heuristic'").fetchone()[0]==40*len(expect)
        assert hh.execute("pragma quick_check").fetchone()[0]=='ok'
    return dict(sets=complete,**totals)
if __name__=='__main__':
    revision_audit()
    for seed in (SEEDS if sys.argv[1]=='all'else (int(sys.argv[1]),)):
        for a in STARTS:
            s=Study(seed,a)
            print(seed,a,verify(s,final='--complete'in sys.argv))
