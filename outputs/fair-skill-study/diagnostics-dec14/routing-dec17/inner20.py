"""Twenty-step shared evaluator. No generated code runs on the host."""
from design import *
from backend import _lock_file
import shutil,threading,contextlib,fcntl,subprocess,select,sqlite3,zlib,atexit,random,itertools,traceback
from concurrent.futures import ThreadPoolExecutor
from types import FunctionType
from statistics import fmean
from functools import lru_cache
from resource_guard import sample
os.umask(0o077)
LOCKS=ROOT/'locks'
LOCKS.mkdir(exist_ok=True)
def init():
    seal(ROOT/'design.json',verif())
    seal(ROOT/'panels.json',CASES)
    if not (ROOT/'limits.json').exists():write(ROOT/'limits.json',dict(network=4,cpu=2))
def check():
    if (ROOT/'STOP').exists() or (DI/'STOP').exists() or shutil.disk_usage(ROOT).free<40.25*2**30:
        raise RuntimeError('Manual STOP or low storage')
def guard():
    check()
    p=ROOT/'health.json'
    while True:
        if p.exists() and (time.time()-p.stat().st_mtime)<20:
            row=read(p)
            if not row['paused']:return
            time.sleep(3);check();continue
        with _lock_file(LOCKS/'health'):
            if p.exists() and time.time()-p.stat().st_mtime<20:continue
            row=sample()
            row['paused']=bool(row['idle']<25 or row['mem_pct']<18 or row['load1']>max(7,1.3*os.cpu_count()))
            if row['free_GiB']<=40.25:raise RuntimeError('Free storage below floor')
            write(p,row)
            if row['paused']:print('Cooling',row,flush=True)
@contextlib.contextmanager
def lane(kind):
    while True:
        guard()
        n=read(ROOT/'limits.json')[kind]
        assert 1<=n<=(3 if kind=='cpu' else 24)
        for j in range(n):
            with (LOCKS/(kind+str(j))).open('a')as fp:
                try:fcntl.flock(fp,fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:continue
                yield j
                return
        time.sleep(.08+random.random()*.17)
workers={}
def discard(k):
    proc=workers.pop(k,None)
    if proc is not None:
        if proc.poll() is None:proc.kill()
        proc.wait()
@atexit.register
def close_workers():
    for k in list(workers):discard(k)
def startworker(k):
    cmd=[shutil.which('node'),'--no-warnings','--v8-pool-size=1','--wasm-num-compilation-tasks=1','--wasm-max-mem-pages=2048','--max-old-space-size=64',str(ROOT/'worker.mjs')]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,env={'PATH':'/usr/bin:/bin'},bufsize=-1)
    workers[k]=proc
    return proc
def batch(source,cases):
    assert len(cases)<=8
    msg=(json.dumps(dict(harness=env.HARNESS,cases=[json.dumps([source,cases])]))+'\n').encode()
    with lane('cpu') as k:
        proc=workers.get(k) or startworker(k)
        try:
            proc.stdin.write(msg);proc.stdin.flush()
            if not select.select([proc.stdout],[],[],12)[0]:
                discard(k)
                return [{'error':'Batch execution failed: TimeoutExpired'} for _ in cases]
            line=proc.stdout.readline()
            if not line:raise RuntimeError('Sandbox closed unexpectedly')
            result=json.loads(line)[0]
        except BaseException:
            discard(k);raise
    if not isinstance(result,dict) or len(result.get('rows',()))!=len(cases):
        return [{'error':'Batch execution failed: ValueError'}for _ in cases]
    ans=[]
    for case,row in zip(cases,result['rows'],strict=True):
        try:
            if 'error' in row:raise ValueError(row['error'])
            cost=env.evaluation.replay_cost(case,row['actions'])
            if not (0<cost<float('inf')):raise ValueError('invalid cost')
            ans.append(dict(cost=cost,actions=row['actions']))
        except (TypeError,ValueError,KeyError,OverflowError)as ex:
            ans.append(dict(error=str(ex)[:220]))
    return ans
def pack(x):return zlib.compress(json.dumps(x,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode(),3)
def unpack(x):return json.loads(zlib.decompress(x))
class Cache:
    def __init__(self,p):
        self.p=p
        p.parent.mkdir(exist_ok=True,parents=True)
        self.l=threading.local()
        db=self.conn()
        db.execute('pragma journal_mode=WAL')
        db.executescript('''create table if not exists api(path text primary key,sig text,arm text,kind text,at real,ip integer,op integer,finish text,data blob);
        create table if not exists scores(k text primary key, data blob);
        create table if not exists roll(tag text primary key, ds text, data blob);
        create index if not exists idx_a on api(arm);''')
    def conn(self):
        if not hasattr(self.l,'db'):
            self.l.db=sqlite3.connect(self.p,timeout=60,isolation_level=None)
            self.l.db.execute('pragma synchronous=NORMAL')
        return self.l.db
    def one(self,q,vals=()):
        v=self.conn().execute(q,vals).fetchone()
        return v
    def score(self,src,sp,f):
        k=digest((sp,f,src))
        old=self.one('select data from scores where k=?',(k,))
        if old:return unpack(old[0])
        cs=CASES[sp][f]
        raw=[row for j in range(0,len(cs),8) for row in batch(src,cs[j:j+8])] if src.strip() else [dict(error='empty code') for _ in cs]
        data=dict(scores=[100*(ref/v['cost']-1)if 'cost'in v else -100. for ref,v in zip(REFERENCES[sp][f],raw,strict=True)],raw=raw)
        self.conn().execute('insert or ignore into scores values(?,?)',(k,pack(data)))
        return unpack(self.one('select data from scores where k=?',(k,))[0])
# The provider's original HTTP transport, response validation, credentials and retry logic.
# Store the full request and completion compressed, with the token receipt in the same DB transaction.
class Gate(c.cityu.Gateway):
    def __init__(self,folder,cache):
        super().__init__(folder)
        self.cache=cache
        fn=c.cityu.Gateway._send
        self.dispatch=FunctionType(fn.__code__,dict(fn.__globals__,save=self.save),fn.__name__,fn.__defaults__,fn.__closure__)
        self.next_slot=os.getpid()%len(self.keys)
    def _log(self,filename,row):
        if filename!='usage.jsonl':return super()._log(filename,row)
        self.local.receipt=row
    def save(self,path,item):
        r=self.local.receipt; rel=str(path.relative_to(self.run_dir))
        assert r['path']==rel and r['arm']==item['arm']
        self.cache.conn().execute('insert into api values(?,?,?,?,?,?,?,?,?)',
          (rel,item['signature'],r['arm'],r['kind'],time.time(),r['input_tokens'],r['output_tokens'],
           item['completion']['choices'][0].get('finish_reason'),pack(item)))
    def ask(self,path,body,arm,kind):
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
                if arm.split('/')[-1]=='readout':cap=10_000_000
                else:cap=30_000_000
                spent=self.cache.one('select coalesce(sum(ip+op),0) from api where arm=?',(arm,))[0]
                if spent+len(encoded)+body['max_tokens']+1024>cap:raise RuntimeError('Token safety ceiling '+arm)
                try:return self.dispatch(self,body,encoded,self.run_dir/path,path,kind,arm,sig)
                except BaseException:
                    self.halt.set();raise
class Study:
    def __init__(self,seed,start):
        self.seed=seed;self.start=start
        self.p=home(seed,start)
        self.db=Cache(self.p/'records.db')
        self.gw=None
    def enable(self):
        guard();self.gw=Gate(self.p,self.db);return self
    def call(self,path,salt,body,system,temp,limit,arm,kind):
        assert self.gw is not None
        num=int(digest(['r17',self.seed,salt])[:7],16)
        request=dict(model=env.MODEL,messages=[dict(role='system',content=system),dict(role='user',content=body)],
            seed=num,user='fair-study-'+str(num),temperature=temp,max_tokens=limit)
        obj=self.gw.ask(path,request,arm,kind)
        return (obj['choices'][0]['message'].get('content')or '').strip()
    def tag(self,j,doc,phase='train'):
        return f'impl/{phase}/{j:04d}/'+digest(doc)[:24]
    def get(self,tag):
        data=self.db.one('select data from roll where tag=?',(tag,))
        if not data:raise KeyError(tag)
        return unpack(data[0])
    def impl(self,j,doc,method,phase='train'):
        assert phase in ('train','readout') and len(doc)<=LIMIT and doc.strip()
        tag=self.tag(j,doc,phase)
        arm=('common' if phase=='train' and j<3 and doc==START[self.start] else method)+'/'+phase
        with _lock_file(LOCKS/('eval-'+digest(tag)[:2])):
            prior=self.db.one('select ds,data from roll where tag=?',(tag,))
            if prior:
                assert prior[0]==digest(doc)
                return unpack(prior[1])
            def family(f):
                trials=[]
                for n in range(1,H+1):
                    prev=trials[-1] if trials else None
                    prompt=c.inner.prompt(doc,f,prev)
                    assert TASK[f] in prompt
                    src=env.strip_fence(self.call(f'{tag}/{f}/{n:02d}',[phase,j,f,n],prompt,'Write a deterministic compact Python heuristic.',.7,CODE_MAX,arm,'heuristic'))
                    rec=self.db.score(src,'design',f)
                    trials.append(dict(source=src,design=rec['scores'],error=next((v['error'] for v in rec['raw'] if 'error'in v),''),iteration=n))
                w=max(trials,key=c.inner.key)
                src=w['source'] if any(v>-100 for v in w['design'])else ''
                return dict(trials=trials,selected=w['iteration'],source=src,design=w['design'],selection=self.db.score(src,'selection',f)['scores'])
            with ThreadPoolExecutor(2)as pool:res=dict(zip(F,pool.map(family,F)))
            r=dict(tag=tag,skill=doc,mode='sequential',trials={f:v['trials']for f,v in res.items()},
                   selected={f:v['selected']for f,v in res.items()},sources={f:v['source']for f,v in res.items()})
            for sp in ['design','selection']:
                r[sp]=[v for row in zip(*(res[f][sp]for f in F),strict=True)for v in row]
            assert self.db.one('select count(*)from api where path>=? and path<?',(tag+'/',tag+'0'))[0]==H*2
            self.db.conn().execute('insert into roll values(?,?,?)',(tag,digest(doc),pack(r)))
            print('roll',time.ctime(),self.seed,self.start,tag,r['selected'],flush=True)
            return r
def preflight():
    init()
    assert all(TASK[f] in c.inner.prompt('test',f) for f in F)
    # A deterministic legal policy and an invalid action. No model calls.
    for f in F:
        src='def select_next_node(current,depot,unvisited,*args): return unvisited[0]'
        xs=CASES['design'][f][:8]
        r=batch(src,xs)
        assert all('cost'in z for z in r),r
        assert [z['cost']for z in r]==[z['cost']for z in env.execute(src,xs)]
        assert all('error' in z for z in batch('def select_next_node(*args):return -1',xs))
        print('WASI',f,'verified',flush=True)
    print('Study',verif()['model'],read(ROOT/'health.json'),flush=True)
def initial():
    init();guard()
    def task(k):
        start,j=k
        s=stores[start]
        s.impl(j,START[start],'common')
    stores={a:Study(SEEDS[0],a).enable()for a in STARTS}
    with ThreadPoolExecutor(6)as pool:list(pool.map(task,itertools.product(STARTS,range(3))))
# Make the previously clarified interfaces visible to both arms, without changing files.
env.evaluation.TASKS=TASK.copy()
if __name__=='__main__':
    os.nice(10)
    if sys.argv[1:] == ['start']:preflight();initial()
    elif sys.argv[1:]==['check']:preflight()
    else:raise SystemExit('Usage: check or start')

