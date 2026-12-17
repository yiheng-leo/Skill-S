"""Run three independent document-optimization chains with upstream SkillOpt."""
import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
UPSTREAM = Path(__file__).resolve().parents[2] / 'third_party/SkillOpt'
sys.path.insert(0, str(UPSTREAM))

from skillopt.config import flatten_config, load_config
from skillopt.engine.trainer import ReflACTTrainer
from skillopt.envs.base import EnvAdapter
from skillopt.model import openai_compatible_backend as backend

STEPS=6

def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value,indent=1,ensure_ascii=False,allow_nan=False))
    tmp.replace(path)

def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()[:20]

class ProviderFailure(BaseException):
    """Prevent a transport interruption being scored as a legitimate empty patch."""

class Adapter(EnvAdapter):
    def __init__(self, seed, slot, folder):
        import shared
        self.harness=shared
        self.seed=seed
        self.slot=slot
        self.folder=folder
        self.step=0
        self.arm="skillopt"

    def setup(self,cfg):
        super().setup(cfg)
        self.analyst_workers=1
        self.failure_only=False
        self.minibatch_size=cfg['minibatch_size']
        self.edit_budget=cfg['edit_budget']

    def get_task_types(self):
        return ['tsp','cvrp','bp']

    def build_train_env(self,batch_size,seed,**kwargs):
        return 'design'

    def build_eval_env(self,env_num,split,seed,**kwargs):
        assert split=='valid_seen'
        return 'selection'

    def record(self, skill):
        path=self.folder/'members'/(digest(skill)+'.json')
        return json.loads(path.read_text()) if path.exists() else None

    def rollout(self,split,skill,out_dir,**kwargs):
        out=Path(out_dir)
        self.step=int(out.parent.name[5:]) if out.parent.name.startswith('step_') else 0
        rec=self.record(skill)
        if rec is None:
            if split!='selection':
                raise RuntimeError('Unexpected unscored skill requested for reflection')
            tag=(f'initial/{self.seed}/{self.slot}' if self.step==0 else
                 f'skillopt/{self.seed}/chain-{self.slot}/step-{self.step}')
            ev=self.harness.evaluate(tag,skill,mode='sequential')
            rec={'tag':tag,'skill':skill,**{k:ev[k] for k in ('sources','design','selection')}}
            save(self.folder/'members'/(digest(skill)+'.json'),rec)
        rows=[]
        for i,(case,score) in enumerate(zip(self.harness.CASES[split],rec[split],strict=True)):
            family=case['family']
            item=f'{family}-{i//3+1}'
            soft=(score+100)/10000
            if not 0<=soft<=1:raise ValueError(f'Out of affine gate range: {score}')
            row=dict(id=item,task_type=family,task_description=f'Write a reusable Python constructive heuristic for {family}; minimize total tour length or bin count. Decisions must be feasible. This instance is {case.get("distribution","unspecified")}.',hard=int(score>0),soft=soft,n_turns=2)
            if score<=0:row['fail_reason']='Retained heuristic matched or underperformed the reference rule.'
            rows.append(row)
            if split=='design':
                source=rec['sources'][family]
                trace=[dict(step=1,action='Heuristic retained after two drafts:\n'+source[:1100],env_feedback=f'Normalized performance {score:+.3f}. Zero matches the reference; higher is better.')]
                save(out/'predictions'/item/'conversation.json',trace)
        save(out/'adapter-results.json',rows)
        return rows

    def chat(self,messages,max_completion_tokens,retries,stage,*,role,**kwargs):
        if [m['role'] for m in messages]!=['system','user'] or role!='optimizer':
            raise RuntimeError(f'Unexpected optimizer message schema in {stage}')
        sig=digest(json.dumps(messages,sort_keys=True))
        tag=f'{self.arm}/{self.seed}/chain-{self.slot}/optimizer/{self.step}/{stage}-{sig}'
        try:
            s=self.harness.llm(tag,messages[1]['content'],system=messages[0]['content'],
                               max_tokens=min(max_completion_tokens,4800),temperature=0.3)
        except (RuntimeError,OSError) as exc:
            raise ProviderFailure(f'Interrupted upstream training at {tag}') from exc
        # Actual billed usage is in the shared gateway ledger, counted across workers.
        return s,dict(prompt_tokens=0,completion_tokens=0,total_tokens=0)

def write_summary(seed):
    d=ROOT/'opt'/f'seed-{seed}'
    with (d/'.summary.lock').open('a') as lock:
        fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
        histories=[]
        for path in d.glob('chain-*/history.json'):
            histories.extend(json.loads(path.read_text()))
        save(d/'history.json',sorted(histories,key=lambda r:(r['step'],r['slot'])))

def train(seed,slot):
    folder=ROOT/'opt'/f'seed-{seed}'/f'chain-{slot}'
    folder.mkdir(parents=True,exist_ok=True)
    starter=json.loads((ROOT/'starters.json').read_text())[slot]
    initial=folder/'initial.md'
    initial.write_text(starter)
    cfg=flatten_config(load_config(str(UPSTREAM/'configs/_base_/default.yaml')))
    cfg.update(env='constructive',out_root=str(folder/'native'),skill_init=str(initial),
               seed=seed*10+slot,num_epochs=6,train_size=24,batch_size=24,
               sel_env_num=36,accumulation=1,analyst_workers=1,
               use_gate=True,gate_metric='soft',eval_test=False,
               use_meta_skill=False,use_slow_update=False,optimizer_model='CS/DeepSeek-V4-Flash-FP8',
               target_model='CS/DeepSeek-V4-Flash-FP8',optimizer_backend='openai_compatible',
               model_backend='openai_compatible',target_backend='openai_compatible')
    save(folder/'config.json',cfg)
    adapter=Adapter(seed,slot,folder)
    native=folder/'native'
    if not (folder/'history.json').exists():
        with patch.object(backend,'_chat_messages_impl',adapter.chat):
            ReflACTTrainer(cfg,adapter).train()
        history=json.loads((native/'history.json').read_text())
        if len(history)!=STEPS:raise RuntimeError('Incomplete training')
        rows=[]
        for step in range(STEPS+1):
            current=(native/'skills'/f'skill_v{step:04d}.md').read_text()
            rec=adapter.record(current)
            if rec is None:raise RuntimeError(f'No source result for retained step {step}')
            path=native/'steps'/f'step_{step:04d}'/'candidate_skill.md'
            cand=starter if step==0 else (path.read_text() if path.exists() else None)
            cand_rec=adapter.record(cand) if cand is not None else None
            action='initial' if step==0 else history[step-1]['action']
            fresh=step==0 or (cand_rec is not None and cand_rec['tag'].endswith(f'/step-{step}'))
            rows.append(dict(step=step,slot=slot,action=action,accepted=step==0 or action.startswith('accept'),
                             proposal_evaluated=fresh,candidate_skill=cand,candidate_result=cand_rec,**rec))
        save(folder/'history.json',rows)
    write_summary(seed)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('seed',type=int);parser.add_argument('slot',type=int)
    args=parser.parse_args()
    d=ROOT/'opt'/f'seed-{args.seed}'/f'chain-{args.slot}'
    d.mkdir(parents=True,exist_ok=True)
    with (d/'.train.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        train(args.seed,args.slot)
