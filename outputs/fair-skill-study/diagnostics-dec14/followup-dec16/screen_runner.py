"""Use the original screening schedule with one readout repeat index per document.

screen.Worker.code's original uniqueness check covers (role, j) for every document.
This is the correct training key, but the common test design intentionally gives
different documents the same draw numbers. Use one validator per frozen text.
Each validator shares the same request ledger. No trainer or prompts change.
"""
import os,sys,subprocess
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import screen
from screen import ctx,t,c,env,read,home,CONF,configure,FOLDER
Original=screen.Worker
class ReadoutWorker(Original):
    def __init__(self,s,live=False):
        super().__init__(s,live)
        self.test_validators={}
    def train(self,limit=5):
        # A completed training run is verified from disk without contacting a model.
        if self.live and (self.path/'frozen.json').exists():
            assert limit==5 and (self.path/'g5.json').exists()
            self.live=False
            try:return super().train(limit)
            finally:self.live=True
        return super().train(limit)
    def code(self,j,doc,role='train'):
        if role=='train':return super().code(j,doc,role)
        assert role==t.ROLE and self.ordinals=={('train',k)for k in range(36)}
        saved=read(self.path/'frozen.json')
        refs,allowed=t.draw_keys(self.s,saved['docs'])
        tag=f'impl/{role}/{self.s}/{j:03d}/'+env.digest(doc)[:24]
        assert len(allowed)==9 and allowed[tag]==(j,doc)
        if doc not in self.test_validators:
            child=Original(self.s,self.live)
            child.used=self.used
            self.test_validators[doc]=child
        # Preserve the original per-prompt, code, budget and duplicate checks.
        return self.test_validators[doc].code(j,doc,role)
def verify(seed):
    configure()
    with patch.object(screen,'Worker',ReadoutWorker):
        x=screen.audit(seed)
    assert x[0]['train_calls']==238 and x[0]['test_calls']==54
    return x
def test():
    configure()
    assert screen.mask()==read(FOLDER/'manifest.json')
    for s in CONF:
        folder=ctx.root(s)
        if not (folder/'frozen.json').exists():continue
        w=ReadoutWorker(s)
        kept,history=w.train()
        assert all(read(folder/f"g{z['generation']}.json")==z for z in history)
        frozen,policy=screen.prepare(s,kept)
        assert frozen==read(folder/'frozen.json') and policy==read(folder/'policy.json')
        refs,jobs=t.draw_keys(s,frozen['docs'])
        assert len(jobs)==9 and len(w.used)==238
        loaded=[]
        for tag,(j,doc)in jobs.items():
            if ctx.lookup(s,tag).exists():
                w.code(j,doc,t.ROLE)
                loaded.append((j,doc))
        if loaded:
            try:w.code(*loaded[0],t.ROLE)
            except AssertionError:pass
            else:raise AssertionError('duplicate not rejected')
        print('Checked five rounds without API',s,len(loaded),'already computed')
if __name__=='__main__':
    os.umask(0o077)
    configure()
    if sys.argv[1]=='test':test()
    elif sys.argv[1]=='report':
        with patch.object(screen,'Worker',ReadoutWorker):screen.report()
    elif sys.argv[1]=='worker':
        s=int(sys.argv[2]);assert s in CONF and (home(s)/'end.json').exists()
        with patch.object(screen,'Worker',ReadoutWorker):screen.run(s)
        # Training redirects the common runner's output directory. Start the audit
        # with its default source path so it can verify the original code hashes.
        os.execv(sys.executable,[sys.executable,'-Bu',__file__,'audit',str(s)])
    elif sys.argv[1]=='audit':
        s=int(sys.argv[2]);assert s in CONF
        verify(s)
        print('verified',s,flush=True)
    else:
        os.nice(14)
        ids=list(map(int,sys.argv[1:]))
        assert ids and len(ids)==len(set(ids))and all(s in CONF and (home(s)/'end.json').exists()for s in ids)
        def work(s):
            directory=ctx.root(s);directory.mkdir(parents=True,exist_ok=True)
            with (directory/'run.log').open('a',buffering=1)as f:
                r=subprocess.run([sys.executable,'-Bu',__file__,'worker',str(s)],stdout=f,stderr=subprocess.STDOUT)
            print(s,r.returncode,flush=True)
            return r.returncode
        with ThreadPoolExecutor(3)as pool:events=list(pool.map(work,ids))
        raise SystemExit(int(any(events)))
