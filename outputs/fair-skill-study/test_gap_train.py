"""Offline checks using archived training evaluations + isolated reference-path replay."""
import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import gap_train as g


def check():
    cases=g.read(g.ROOT/'instances.json')
    src=g.read(g.ROOT/'skills'/'seed-101'/'state.json')
    members=src['members']
    records=[g.read(g.ROOT/'records'/(m['eval_tag']+'.json')) for m in members]
    class Fake:
        CASES=cases
        STARTERS=[m['skill'] for m in members[:3]]
        def __init__(self):self.calls=[]
        def llm(self,tag,prompt,**settings):
            assert settings==dict(system=g.SYSTEM,temperature=.3,max_tokens=600)
            self.calls.append(tag)
            return 'fixture candidate '+tag
        def evaluate(self,tag,skill):
            ix=int(tag.split('/')[-1][1:])-1 if '/s' in tag else int(tag.split('/')[-1])
            return records[ix%len(records)]
    marks=[]
    def offline_moves(*args):
        marks.append(args[3]['donor'])
        return []
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)
        env=Fake()
        with contextlib.redirect_stdout(io.StringIO()):
            g.train(101,env,folder,3,offline_moves)
            original=(folder/'r3.json').read_bytes()
            g.train(101,env,folder,11,offline_moves)
            g.train(101,env,folder,3,offline_moves)
        assert (folder/'r3.json').read_bytes()==original and len(env.calls)==33 and len(marks)>0
        assert len(g.read(folder/'state.json')['history'])==36
        assert [d['slot'] for d in g.read(folder/'final.json')['docs']]==[0,1,2]
        first=[g.read(folder/'feedback'/f's{x:02}.json')['focus'] for x in (4,5,6)]
        assert [r['family'] for r in first]==list(g.FAMILIES) and all(r['donor'] is None for r in first)
        for gen in range(1,12):
            ids=[g.read(folder/'feedback'/f's{x:02}.json')['archive'] for x in range(3*gen+1,3*gen+4)]
            assert ids[0]==ids[1]==ids[2] and len(ids[0])==3*gen
        simple=[dict(family=f) for f in g.FAMILIES]
        a=dict(id='p',design_both=[-70,0,0],valid_both=[False,True,True])
        d=dict(id='q',design_both=[0,100,0],valid_both=[True]*3)
        assert g.analyze([a],[a,d],simple,2,1)['opportunities']==dict(tsp=0,cvrp=20,bp=0)
        lookup={m['id']:m for m in members}
        for m,rec in zip(members,records,strict=True):m['valid_both']=g.validity(rec,cases['design'])
        seen=None
        for gen,snap in enumerate(src['rounds'][1:-1],start=2):
            parents=[lookup[k] for k in snap['retained']]
            archive=[lookup[k] for k in dict.fromkeys(x['candidate_id'] for x in src['history'][:3*gen] if x['candidate_id'])]
            focus=g.analyze(parents,archive,cases['design'],gen,0)
            if focus['donor'] and focus['family'] in ('tsp','cvrp'):
                moves=g.probe_moves(lookup[focus['donor']],parents,cases['design'],focus,folder,101)
                seen=dict(generation=gen,focus=focus['family'],donor=focus['donor'],support=focus['support'],moves=moves)
                break
        assert seen is not None
        print(json.dumps(dict(mocked_slots=36,resume=True,same_batch_archives=True,real_design_probe=seen),indent=2))
if __name__=='__main__':check()
