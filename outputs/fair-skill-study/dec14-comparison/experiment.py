"""Run the pinned 14 Dec study. Usage: check, run, or resume with run. No new paid requests on check."""
from common import *
from common import _lock_file
import evo_adapter,trace_adapter,blind
from assess import score_draw
from itertools import product
AD={'evo':(evo_adapter,'EvoSkill'),'trace':(trace_adapter,'Trace2Skill')}
SOURCES=Path(__file__).resolve().parent
def initial(s,j):
    tag=f'fair-confirm-common/{s}/initial/{j}'
    v=read(ROOT/'records'/(tag+'.json'))
    assert v['skill']==read(BASE/'frozen.json')['teams'][str(s)]['texts']['initial'][j]
    assert v['signature']==env.digest([tag,v['skill'],'sequential'])
    return v
def validate():
    readonly_check()
    for a,(module,n) in AD.items():
        module._prompts(REF/n)
        assert subprocess.check_output(['git','-C',str(REF/n),'rev-parse','HEAD'],text=True).strip()==module.REVISION
    for s,j in product(SEEDS,range(3)):initial(s,j)
    for k in ('joint','native'):
        for s in SEEDS:
            if (HERE/'choices'/k/f'{s}.json').exists():blind.commit(k,s)
    assert shutil.which('node')
    print('OK: shared starts, model, panels, test seed mapping and pinned templates',flush=True)
def manifest():
    paths=['evo_adapter.py','trace_adapter.py','common.py','blind.py','blind_score.py','experiment.py','protocol.md']
    return dict(shared={str(k.relative_to(ROOT)):sha(k) for k in [ROOT/'fair_shared.py',ROOT/'assess.py',BASE/'frozen.json',BASE/'training-inputs.json',BASE/'instances.json']},files={n:sha(SOURCES/n) for n in paths},seeds=list(SEEDS),model=env.MODEL,upstream={a:z[0].REVISION for a,z in AD.items()})
class Context:
    def __init__(self,arm,s,j):
        self.arm=arm;self.seed=s;self.slot=j;self.repo=REF/AD[arm][1]
        self.first=initial(s,j);self.start=self.first['skill']
        self.design=env.CASES['design']
        self.tasks={f:env.evaluation.TASKS[f]+'\n'+env.evaluation.CONTRACT for f in env.FAMILIES}
        self.run=f'train/{arm}/{s}/{j}'
        self.folder=HERE/self.run
        self.log=[]; self.asks=[]
    def add(self,d):
        if len(self.log)>=12:raise ValueError('too many evaluations')
        self.log.append(d)
        write(self.folder/'events.json',dict(slots=self.log,requests=self.asks))
    def skip(self,reason):
        self.add(dict(skipped=reason))
    def save(self,label,obj):
        assert re.fullmatch(r'[a-zA-Z0-9_-]+',label)
        write(self.folder/(label+'.json'),obj)
    def ask(self,label,prompt,system='Return only the requested response.',temperature=0.3,max_tokens=1800):
        health()
        assert re.fullmatch(r'[a-zA-Z0-9_-]+',label) and len(self.asks)<80 and label not in self.asks
        self.asks.append(label)
        return call('operator',self.run+'/ops/'+label,prompt,system,seedof([NS,self.seed,self.slot,label]),temperature,max_tokens)
    def evaluate(self,skill):
        health()
        i=len(self.log)
        if not 0<=i<12 or not 0<len(skill)<=9000:raise ValueError('evaluation budget or skill length')
        if i==0:
            assert skill==self.start
            z=self.first
        else:
            tag=f'{NS}/{self.run}/eval{i:02d}'
            z=env.evaluate(tag,skill)
        assert z['skill']==skill and len(z['selection'])==36 and len(z['design'])==84
        self.add(dict(tag=z['tag'],sha=digest(skill),selection=fmean(z['selection']),design=fmean(z['design'])))
        print('evaluation',self.arm,self.seed,self.slot,i+1,'operators',len(self.asks),flush=True)
        return z
raw=env.llm
def seeded(tag,*args,**kwargs):
    health()
    p=tag.split('/')
    if p[0]=='lace-rounds-v1-test':
        assert len(p)==8 and p[5]=='inner'
        n=seedof(['lace-rounds-v1-test',*p[1:4],*p[-2:]])
    else:
        assert p[:2]==[NS,'train'] and p[-3]=='inner',p
        n=seedof([NS,*p[3:]])
    return raw(tag,*args,seed=n,**kwargs)
def train(job):
    a,s,j=job
    cx=Context(a,s,j)
    path=cx.folder/'final.json'
    if path.exists():return read(path)
    res=AD[a][0].train(cx)
    assert len(cx.log)==12 and any(x.get('sha')==digest(res) for x in cx.log)
    data=dict(text=res,log=cx.log,asks=cx.asks,revision=AD[a][0].REVISION,starter=digest(cx.start))
    lock(path,data)
    return data
def test(job):
    a,s,j,rep=job
    health()
    bundle0=bundle(a,s)
    receipt=read(HERE/'choices'/a/f'{s}.json')
    assert receipt['texts']==digest(bundle0) and receipt['instances']==sha(BASE/'instances.json')
    tag=mapping(a,s)[j][rep]
    target=HERE/'readout'/a/str(s)/f'{j}-{rep}.json'
    if target.exists():
        assert read(target)['tag']==tag
        return
    rec=env.evaluate(tag,bundle0[j])
    assert rec['skill']==bundle0[j]
    for f in env.FAMILIES:
        for i in [1,2]:
            q=read(ROOT/'calls'/tag/'inner'/f/(str(i)+'.json'))['request']
            assert q['seed']==seedof(['lace-rounds-v1-test',str(s),str(j),str(rep+1),f,str(i)])
            assert ('Fixed skill:\n'+bundle0[j]) in q['messages'][-1]['content']
    with score_mutex:
        v,e=score_draw(rec['sources'],read(BASE/'instances.json')['cases'],env,output=HERE)
    assert len(v)==120
    lock(target,dict(tag=tag,scores=v,errors=e,skill=digest(rec['skill'])))
    print('test',a,s,j,rep,'errors',len(e),flush=True)
score_mutex=threading.Lock()
def run():
    for a,s in product(('joint','native'),SEEDS):blind.commit(a,s)
    lock(HERE/'manifest.json',manifest())
    env.llm=seeded
    for s in SEEDS:
        health()
        for a in AD:
            with ThreadPoolExecutor(3) as pool:
                docs=list(pool.map(train,[(a,s,j) for j in range(3)]))
            lock(HERE/'trained'/a/f'{s}.json',dict(texts=[d['text'] for d in docs],seed=s,arm=a))
        print('frozen',s,flush=True)
        blind.run(list(AD),[s])
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(test,[(a,s,j,r) for j,r,a in product(range(3),range(3),AD)]))
        print('COMPLETE',s,flush=True)
    lock(HERE/'complete.json',dict(seeds=list(SEEDS),manifest=sha(HERE/'manifest.json')))
if __name__=='__main__':
    validate()
    if sys.argv[1]=='run':
        with _lock_file(HERE/'runner.lock'):
            network()
            run()

