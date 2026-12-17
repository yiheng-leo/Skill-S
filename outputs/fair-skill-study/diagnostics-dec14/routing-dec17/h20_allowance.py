"""Local safety bound for the fixed 189-opportunity H20 workload.

This is an operational adapter, never used for adding a proposal or recharging work.
The original gateway, the readout ceiling and any provider or account cap are unchanged.
Only apply to the primary 189 training opportunities in this routing study. The signed
training protocol fixes a number of opportunities, not the length of model inputs.
"""
from pathlib import Path
import json,hashlib,inspect,re
import inner20 as core
from backend import _lock_file
from inner20 import Gate,LOCKS,digest,lane,unpack,ROOT,CAP,H,CODE_MAX,PROPOSE,SEEDS,STARTS
PRIMARY=40_000_000
def check_role(folder,path,arm,kind,body):
    assert __debug__ and CAP==189 and H==20 and CODE_MAX==2200 and PROPOSE==2400
    assert folder in {ROOT/'runs'/str(seed)/a for a in STARTS for seed in SEEDS}
    assert arm in ('set/train','opt/train')
    fields=path.split('/')
    if kind=='heuristic':
        assert fields[:2]==['impl','train'] and len(fields)==6
        assert 3<=int(fields[2])<CAP and fields[4]in ('tsp','cvrp') and 1<=int(fields[5])<=H
        assert body['max_tokens']==CODE_MAX
    else:
        assert kind=='operator'
        if arm=='set/train':
            assert fields[:2]==['ops','set'] and len(fields)==3
            assert 1<=int(fields[2])<CAP//3 and body['max_tokens']==PROPOSE
        else:
            from native20 import pos
            assert fields[:2]==['ops','opt']and len(fields)==5
            assert 0<=int(fields[2])<=2 and 0<=pos(fields[3],int(fields[2]))<CAP
            assert body['max_tokens']<=8000
class H20Gate(Gate):
    def ask(self,path,body,arm,kind):
        if arm not in ('set/train','opt/train'):
            return super().ask(path,body,arm,kind)
        check_role(self.run_dir,path,arm,kind,body)
        assert self.run_dir.joinpath(path).resolve().is_relative_to(self.run_dir)
        encoded=json.dumps(body,sort_keys=True,ensure_ascii=False).encode()
        sig=hashlib.sha256(encoded).hexdigest()
        if any(k.encode() in encoded for k in self.keys):raise RuntimeError('Credential material in request')
        # Striped interprocess locks bound the number of lock files independently of #calls.
        with _lock_file(LOCKS/('api-'+digest(path)[:3])):
            prior=self.cache.one('select sig,data from api where path=?',(path,))
            if prior:
                if prior[0]!=sig:raise RuntimeError('Request changed: '+path)
                return unpack(prior[1])['completion']
            with lane('network'):
                if self.halt.is_set():raise RuntimeError('Gateway paused')
                cap=PRIMARY
                spent=self.cache.one('select coalesce(sum(ip+op),0) from api where arm=?',(arm,))[0]
                if spent+len(encoded)+body['max_tokens']+1024>cap:raise RuntimeError('Token safety ceiling '+arm)
                try:return self.dispatch(self,body,encoded,self.run_dir/path,path,kind,arm,sig)
                except BaseException:
                    self.halt.set();raise
def validate():
    assert core.sha(ROOT/'inner20.py')==core.read(ROOT/'design.json')['code']['inner20.py']
    start='        assert self.run_dir.joinpath(path)'
    def valid_body(fn):return inspect.getsource(fn).split(start,1)[1]
    old=valid_body(Gate.ask)
    new=valid_body(H20Gate.ask)
    same=old.replace("                if arm.split('/')[-1]=='readout':cap=10_000_000\n                else:cap=30_000_000","                cap=PRIMARY")
    assert same==new and old!=new
def review():
    validate()
    for a in STARTS:
        s=core.Study(SEEDS[0],a)
        entries=s.db.conn().execute("select path,arm,kind,data from api where arm in ('set/train','opt/train')")
        n=0
        for path,arm,kind,blob in entries:
            check_role(s.p,path,arm,kind,unpack(blob)['request'])
            n+=1
        print(a,n,'saved calls passed the scope test')
    for path,role in [('impl/train/0189/doc/tsp/01','heuristic'),('ops/set/0063','operator')]:
        try:check_role(s.p,path,'set/train',role,dict(max_tokens=CODE_MAX if role=='heuristic'else PROPOSE))
        except AssertionError:pass
        else:raise AssertionError('Out of range call accepted')
    print('Out-of-budget calls were rejected.')
if __name__=='__main__':review()

