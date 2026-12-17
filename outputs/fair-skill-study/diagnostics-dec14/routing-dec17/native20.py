"""Task adapter to the pinned Microsoft SkillOpt trainer; one process per chain."""
from inner20 import *
from backend import _lock_file
from unittest.mock import patch
from types import SimpleNamespace
import re
op=c.opt
nb=op.native
pinned=op.pinned
class Loader(nb.BaseDataLoader):
    def plan_train_epoch(self,*,epoch,steps_per_epoch,accumulation,batch_size,seed,**kw):
        assert (steps_per_epoch,accumulation,batch_size)==(2,1,28)
        self.epoch=epoch
        ids=random.Random(seed+epoch*1000).sample(range(28),28)
        order=[2*i+k for i in ids for k in range(2)]
        return [nb.BatchSpec('train','design',s,28,order[28*j:28*(j+1)])for j,s in enumerate(self.make_base_seeds(2,1,seed))]
    def build_train_batch(self,batch_size,seed,**kw):
        assert batch_size==20
        rng=random.Random(seed)
        ix=[2*j+f for f in range(2)for j in rng.sample(range(28),10)]
        rng.shuffle(ix)
        return nb.BatchSpec('train','design',seed,len(ix),ix)
    def build_eval_batch(self,env_num,split,seed,**kw):
        assert env_num==24 and split=='valid_seen'
        return nb.BatchSpec('eval','selection',seed,24,list(range(24)))
def pos(stage,slot):
    return c.x.ordinal('candidate/'+stage,'opt',slot,3)
def api_bucket(stage,slot):
    return 'opt' if pos(stage,slot)<CAP else 'opt-extra'
PROGRAM=re.compile(r'<program-([0-9a-f]{20})>')
class Router(nb.RoutingAndPacking):
    def __init__(self,s,slot,folder):
        self.s=s;self.seed=s.seed;self.slot=slot;self.folder=folder;self.step='initial'
        self.harness=SimpleNamespace(CASES=SPLITS,FAMILIES=F)
        self.loader=Loader()
        self.book={}
        self.s.db.conn().execute('create table if not exists programs(id text primary key,src text)')
        for p in (self.folder/'members').glob('*.json'):
            info=read(p);self.book[info['skill']]=info
    def lookup(self,text):
        info=self.book.get(text)
        if info is None:
            info=next((v for k,v in self.book.items()if nb.inject_empty_slow_update_field(k)==text),None)
        if info is None:return None
        if info.get('over'):return info
        return dict(self.s.get(info['cache_tag']),cache_tag=info['cache_tag'])
    def record(self,skill):
        j=pos(self.step,self.slot)
        over=len(skill)>LIMIT or not skill.strip()
        if over:
            v=dict(skill=skill,over=True,cache_tag=f'over/{self.slot}/{self.step}',selection=[-100.]*24)
        else:
            rec=self.s.impl(j,skill,api_bucket(self.step,self.slot))
            v=dict(skill=skill,cache_tag=rec['tag'],stage=self.step)
        seal(self.folder/'members'/(nb.digest(skill)+'.json'),v)
        self.book[skill]=v
        return self.lookup(skill)
    def reg(self,src):
        k=nb.digest(src)[:20]
        self.s.db.conn().execute('insert or ignore into programs values(?,?)',(k,src))
        return '<program-'+k+'>'
    def expand(self,content):
        # Every case in a family observes the very same sequence of programs.
        # Include each distinct source once per model request with repeated references.
        seen=set()
        def resolve(m):
            k=m[1]
            if k in seen:return m[0]+' (same source)'
            seen.add(k)
            row=self.s.db.one('select src from programs where id=?',(k,))
            if row is None:return m[0]
            assert nb.digest(row[0])[:20]==k
            return m[0]+'\n'+row[0]
        return PROGRAM.sub(resolve,content)
    def rollout(self,env,skill,out_dir,**kwargs):
        guard()
        out=Path(out_dir);parent=out.parent.name
        if parent.startswith('step_'):self.step='fast-'+str(int(parent[5:]))
        elif parent.startswith('epoch_'):self.step='slow-'+str(int(parent[6:]))
        split=env[0]['split']
        info=self.lookup(skill)
        if info is None:
            if split!='selection':raise nb.ProviderFailure('No selection record for reflected skill: '+str(out))
            try: info=self.record(skill)
            except Exception as e:raise nb.ProviderFailure('Provider or score failure '+self.step)from e
        result=[]
        for item in env:
            i=item['index'];f=item['task_type']
            assert F[i%2]==f and SPLITS[split][i]['id']==item['id']
            value=info[split][i]
            soft=(value+100)/10000
            assert 0<=soft<=1
            row=dict(id=item['id'],task_type=f,task_description=item['task_description'],hard=int(value>0),soft=soft,n_turns=0 if info.get('over')else H)
            if value<=0:row['fail_reason']='Invalid heuristic.' if value==-100 else 'Matched or underperformed the reference heuristic.'
            result.append(row)
            if split=='design':
                trace=[]
                for trial in info['trials'][f]:
                    score=trial['design'][i//2]
                    msg=f'Draft score on this instance {score:+.4f}. Zero matches the reference. Higher is better.'
                    if score==-100 and trial.get('error'):msg+=' Example evaluation error from this draft on the design panel: '+trial['error']
                    if trial['iteration']==info['selected'][f]:msg+=' The shared evaluator retained this draft on the whole design panel.'
                    trace.append(dict(step=trial['iteration'],action=self.reg(trial['source']),env_feedback=msg))
                nb.save(out/'predictions'/item['id']/'conversation.json',trace)
        nb.save(out/'adapter-results.json',result)
        return result
    def chat(self,messages,max_completion_tokens,retries,stage,*,role,**kw):
        if stage in pinned.LONG_ROLES:self.step='slow-'+str(self.loader.epoch)
        assert [m['role']for m in messages]==['system','user'] and role=='optimizer'
        msg=self.expand(messages[1]['content'])
        prompt=CONTEXT+'\n\n'+msg
        system=messages[0]['content']
        sig=digest([system,prompt])
        tag=f'ops/opt/{self.slot}/{self.step}/{stage}-{sig}'
        try:
            ans=self.s.call(tag,['skillopt',self.slot,self.step,stage,sig],prompt,system,.3,min(8000,max_completion_tokens),api_bucket(self.step,self.slot)+'/train','operator')
        except Exception as exc:raise nb.ProviderFailure('Provider interrupted '+tag)from exc
        return ans,dict(prompt_tokens=0,completion_tokens=0,total_tokens=0)
def run(s,slot,epochs):
    assert slot in range(3)and epochs>=21
    guard();p=s.p/'opt'/str(slot);p.mkdir(exist_ok=True,parents=True)
    with _lock_file(p/'chain.lock'):
        file=p/f'e{epochs:03d}.json'
        if file.exists():return read(file)['skill']
        starter=START[s.start]
        path=p/'initial.md'
        if not path.exists():path.write_text(starter)
        assert path.read_text()==starter
        cfg=op._config(p,s.seed,slot,epochs,env.MODEL)
        cfg.update(train_size=56,batch_size=28,sel_env_num=24)
        # Resume recognized by native trainer's runtime_state and step histories.
        adapter=Router(s,slot,p)
        with pinned.six_places(),patch.object(nb.backend,'_chat_messages_impl',adapter.chat):
            nb.ReflACTTrainer(cfg,adapter).train()
        rows,best=op._readout(adapter,starter,p,epochs)
        assert len(rows)==3*epochs and rows[0]['skill']==starter
        rec=dict(epochs=epochs,skill=best['skill'],slot=slot,history=rows)
        seal(file,rec)
        print('SkillOpt complete',s.seed,s.start,slot,epochs,flush=True)
        return rec['skill']
def check_config():
    l=Loader()
    for e in range(1,22):
        batches=l.plan_train_epoch(epoch=e,steps_per_epoch=2,accumulation=1,batch_size=28,seed=3)
        assert sorted(batches[0].payload+batches[1].payload)==list(range(56))
        assert [sum(i%2 for i in b.payload)for b in batches]==[14,14]
    steps=['initial']
    for i in range(1,43):
        steps.append('fast-'+str(i))
        if i>=4 and i%2==0:steps.append('slow-'+str(i//2))
    assert [pos(k,j)for k in steps for j in range(3)]==list(range(CAP))
    print('Verified 21 epochs, 56 design inputs per epoch, 189 matched opportunities')

