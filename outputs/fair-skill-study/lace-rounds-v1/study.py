"""Full multi-generation pilot. check mode never calls the model. No upstream source changes."""
from pathlib import Path
import os,sys,time,shutil,json,fcntl,threading,itertools,hashlib,statistics
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
for v in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS'):os.environ[v]='1'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path[:0]=[str(ROOT/'lace-mini-v1'),str(ROOT)]
import operators as pilot
from operators import env,base,prior,mechanism,alg,FAMILIES,SEEDS,sha,read,write,digest,lock_json,np
from confirm_native import check_inputs
from confirm_run import anchor
from replicate_hybrid import cases_in,fingerprint
from assess import make_panel
from collections import Counter
NS=HERE.name
TEST=NS+'-test'
BASE='fair-confirm-skill'
ARMS=('original','LR','SYN','joint')
NAMES=('initial','native')+ARMS
SLOTS={'LR':((1,0),(3,0),(5,0)),'SYN':((1,1),(4,1),(5,2))}
starts=check_inputs()
assert ROOT==pilot.ROOT and env.llm==base.raw and env.MODEL=='CS/DeepSeek-V4-Flash-FP8'
class Guard:
    last=0
    lock=threading.Lock()
    def check(self,heavy=True):
        if (HERE/'STOP').exists() or shutil.disk_usage(ROOT).free<=40.12*2**30:raise SystemExit('storage/stop')
        if not heavy or time.monotonic()-self.last<24:return
        with self.lock:
            while time.monotonic()-self.last>=24:
                row=pilot.sample()
                write(HERE/'health.json',row)
                if row['free_GiB']<=40.12:raise SystemExit('storage')
                if row['idle']>=22 and row['mem_pct']>=18:
                    self.last=time.monotonic();return
                print('Cooling down',row,flush=True)
                time.sleep(24);self.check(False)
guard=Guard()
def record(tag):return read(ROOT/'records'/(tag+'.json'))
def request(tag):return read(ROOT/'calls'/(tag+'.json'))
def val(req,seed,messages,temperature,limit):
    return req==dict(model=env.MODEL,seed=seed,user='fair-study-'+str(seed),messages=messages,temperature=temperature,max_tokens=limit)
def texts(s,k):
    if k=='initial':return starts
    if k=='native':return [read(base.R/f'seed-{s}/chain-{i}/final.json')['skill'] for i in range(3)]
    return [m['skill'] for m in read(base.R/f'seed-{s}/set/final.json')['docs']]
def controller(s):
    saved=base.state(s)
    m=saved['members']
    assert [v['skill'] for v in m[:3]]==starts
    assert len(saved['rounds'])==6 and len(m)==18
    for z in m:
        a,b=(record(k) for k in z['tags'])
        for r in [a,b]:
            assert r['signature']==env.digest([r['tag'],z['skill'],'sequential'])
        assert alg.member(env,[a,b],z['tags'],z['id'],z['skill'],z['operator'],z['parents'])==z
    return saved
def panel():
    path=HERE/'instances.json'
    if path.exists():return read(path)
    prev=set()
    for folder,dirs,files in os.walk(ROOT.parent):
        dirs[:]=[n for n in dirs if n not in ('calls','scores','program-scores','records','logs','locks','__pycache__',NS,'.git','node_modules')]
        for f in files:
            if f in ('instances.json','panels.json','panel.json','locked.json','cases.json'):
                prev.update(fingerprint(c) for c in cases_in(read(Path(folder)/f)) if ('items' in c or 'coordinates' in c))
    cases=make_panel(env.benchmarks,panel_key=NS+'/blind-dec13-2026')
    for c in cases:c['id']=c['id'].replace('confirm-','multi-')
    ids=set(map(fingerprint,cases))
    assert len(prev)>=2544 and len(ids)==120 and not prev&ids
    assert set(Counter((v['family'],v['size'],v['group'])for v in cases).values())=={10}
    lock_json(path,dict(checked=len(prev),cases=cases))
    return read(path)
def prereg():
    guard.check(False)
    files=read(base.R/'locked.json')['files']
    for f,h in files.items():assert sha(ROOT/f)==h,f
    source=['lace-mini-v1/operators.py','mini-set-v1/train.py',NS+'/study.py',NS+'/plan.md','resource_guard.py']
    conf=[f'confirm-study/seed-{s}/'+f for s in SEEDS for f in ['set/state.json','set/final.json',*[f'chain-{i}/final.json' for i in range(3)]]]
    data=dict(name=NS,source={f:sha(ROOT/f) for f in source+conf+list(files)},seeds=SEEDS,slots=SLOTS,
        model=env.MODEL,cases=digest(panel()),initial=digest(starts))
    lock_json(HERE/'training-lock.json',data)
def tag0(s,mid):return f'{BASE}/{s}/{mid}'
def pairedseed(tag):
    a=tag.split('/')
    if a[0]==NS:
        assert a[2].startswith('s') and len(a) in (5,8)
        key='/'.join([BASE,*a[1:3],*a[4:]])
        return int(env.digest(key)[:7],16)
    assert a[0]==TEST and len(a)==8 and a[5]=='inner'
    return int(env.digest([TEST,*a[1:4],*a[-2:]])[:7],16)
def paired(tag,*args,**kwargs):
    guard.check()
    assert 'seed' not in kwargs
    return base.raw(tag,*args,seed=pairedseed(tag),**kwargs)
class Editor:
    CASES=env.CASES
    evaluation=env.evaluation
    def __init__(self,dry):self.dry=dry
    def llm(self,tag,prompt,system,temperature,max_tokens):
        assert tag.startswith(BASE+'/') and tag.endswith('/propose')
        archived=request(tag)
        seed=int(env.digest(tag)[:7],16)
        msg=[dict(role='system',content=system),dict(role='user',content=prompt)]
        old=archived['request']
        assert val(old,seed,old['messages'],temperature,max_tokens)
        if old['messages']==msg:
            self.key=tag
            return env.strip_fence(archived['completion']['choices'][0]['message'].get('content') or '')
        assert not self.dry,tag
        self.key=tag.replace(BASE,NS,1).replace('/propose','/p'+digest(msg)[:26]+'/propose')
        assert pairedseed(self.key)==seed
        return env.llm(self.key,prompt,system=system,temperature=temperature,max_tokens=max_tokens)
def lace(s,op,g,j,old,editor,key):
    # Pilot parent rule and instructions. Use the CURRENT branch's parents; no last-round lookup.
    ranks=pilot.ranks(prior.data(old)[:,:,:84].mean(1))
    av=ranks.mean(1)
    rng=np.random.default_rng(int(digest([NS,'parents',s,op,g,j])[:13],16))
    def draw(w):return int(rng.choice(len(w),p=w/w.sum()))
    ids=[draw(1/av)]
    if op=='SYN':
        v=av.copy();v[ids[0]]=0
        ids=sorted(ids+[draw(v)],key=av.__getitem__)
    msg=['Interfaces provided separately:\n'+'\n'.join(env.evaluation.TASKS.values()),env.evaluation.CONTRACT,pilot.GOAL[op],
        'Use A as the edit base. A whole-range replacement is allowed. The result must stand alone for a new agent who will see only one interface.',
        'Mean design rank out of 3 (1 best, ties share rank): '+', '.join(f'{c} = {av[i]:.3f}' for c,i in zip('ABC',ids))]
    if op=='SYN':
        i,k=ids
        w=int((ranks[i]<ranks[k]).sum());l=int((ranks[k]<ranks[i]).sum())
        msg.append(f'84 design cases: A wins {w}, B wins {l}, ties {84-w-l}.')
        msg.append('B for comparison:\n'+old[k]['skill'])
    parent=old[ids[0]]['skill']
    msg.append('A to edit:\n'+'\n'.join(f'{i} | {line}' for i,line in enumerate(parent.splitlines(),1)))
    msg.append('Return your reason and changes as JSON.')
    raw=editor.llm(key+'/propose','\n\n'.join(msg),system=mechanism.SYSTEM,temperature=.45,max_tokens=950)
    return op,[old[i]['id'] for i in ids],mechanism.parse(raw,parent)
def proposal(s,arm,g,j,old,m,dry):
    mid=m['id']
    key=tag0(s,mid)
    editor=Editor(dry)
    todo=next((op for op,loc in SLOTS.items() if arm in [op,'joint'] and (g,j) in loc),None)
    if todo:
        assert m['operator']=={'LR':'LS','SYN':'CS'}[todo]
        op,ps,text=lace(s,todo,g,j,old,editor,key)
    else:op,ps,text=mechanism.author(editor,key,g,j,old)
    assert set(ps)<=set(x['id'] for x in old)
    if text==m['skill']:
        tags=m['tags']
        assert tags==[key+'/a',key+'/b']
        for tag in tags:
            for f in FAMILIES:
                for n in ('1','2'):
                    t=f'{tag}/inner/{f}/{n}'
                    req=request(t)['request']
                    assert val(req,int(env.digest(t)[:7],16),req['messages'],.7,2200)
                    assert text in req['messages'][-1]['content']
        candidate=dict(m,operator=op,parents=ps)
    else:
        assert not dry
        prefix=f'{NS}/{s}/{mid}/d{digest(text)[:26]}'
        tags=[prefix+'/a',prefix+'/b']
        rs=[]
        for t in tags:
            guard.check()
            rs.append(env.evaluate(t,text))
        candidate=alg.member(env,rs,tags,mid,text,op,ps)
    if dry:assert candidate==m
    return candidate,editor.key
def team_stats(team):
    a=prior.data(team)
    return dict(ids=[v['id'] for v in team],merit=prior.merit(team),selection=float(a.mean(1)[:,84:].max(0).mean()),
        design=float(a.mean(1)[:,:84].max(0).mean()),invalid=int((a==-100).sum()))
def history(s,arm,ref,dry=False):
    old=ref['members'][:3]
    decisions=[team_stats(old)]
    members=list(old)
    keys={}
    for g in range(1,6):
        new=[]
        for j in range(3):
            rec=ref['members'][g*3+j]
            c,k=proposal(s,arm,g,j,old,rec,dry)
            new.append(c);keys[c['id']]=k
        winners=list(prior.choose(old+new))
        step=team_stats(winners)
        step.update(ops=[x['operator'] for x in new],accepted=[x['operator'] for x in new if x['id'] in step['ids']],
                    new=[x['skill'] not in [t['skill'] for t in old] for x in new])
        if arm=='original':
            assert step['ids']==ref['rounds'][g]['retained']
            assert abs(step['selection']-ref['rounds'][g]['selection_mean'])<1e-8
        decisions.append(step)
        members.extend(new)
        old=winners
        if not dry:
            log=dict(seed=s,arm=arm,members=members,rounds=decisions,requests=keys)
            lock_json(HERE/'history'/str(s)/arm/f'g{g}.json',log if g==5 else decisions)
            print(s,arm,g,','.join(step['ops']),'kept',','.join(step['ids']),round(step['selection'],3),flush=True)
    assert len(members)==18 and len(keys)==15
    return old
def worker(s):
    ref=controller(s)
    for arm in ARMS:history(s,arm,ref)
    print('seed',s,'complete',flush=True)
def run():
    prereg()
    if sys.argv[1]=='check':
        for s in SEEDS:
            winners=history(s,'original',controller(s),dry=True)
            assert [m['skill'] for m in winners]==texts(s,'original')
        print('Validated 90 original proposals, control selections, shared starting texts and panel.',panel()['checked'])
        return
    assert sys.argv[1]=='train'
    guard.check()
    with (HERE/'train.lock').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_NB|fcntl.LOCK_EX)
        with patch.object(env,'llm',paired),ThreadPoolExecutor(2) as ex:
            list(ex.map(worker,(701,801,702,802,703,803)))
if __name__=='__main__':run()
