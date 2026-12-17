"""Sensitivity analysis with upstream longitudinal and meta mechanisms active."""
import json
import random
import fcntl
import sys
from pathlib import Path
from unittest.mock import patch
from opt import ROOT, UPSTREAM, Adapter, backend, ReflACTTrainer, flatten_config, load_config, digest, save
from skillopt.optimizer.slow_update import inject_empty_slow_update_field

def clean_empty(text):
    marker='\n\n<!-- SLOW_UPDATE_START -->\n<!-- SLOW_UPDATE_END -->\n'
    return text[:-len(marker)] if text.endswith(marker) else text

class FullAdapter(Adapter):
    def __init__(self,*args):
        super().__init__(*args)
        self.arm='skillopt-full'

    def items(self,split,indices):
        return [dict(id=f'{self.harness.FAMILIES[i%3]}-{i//3+1}',index=i,split=split,
                     task_description=f'Design a feasible heuristic for {self.harness.CASES[split][i]["group"]} {self.harness.FAMILIES[i%3]}.')
                for i in indices]

    def build_train_env(self,batch_size,seed,**kwargs):
        if batch_size==12:
            part=seed-self._cfg['seed']-1
            if part not in (0,1):raise ValueError(f'Unexpected batch seed {seed}')
            # Each disjoint half covers four instances per family.
            idx=[3*j+k for j in range(part*4,(part+1)*4) for k in range(3)]
        else:
            assert batch_size==20
            idx=random.Random(seed).sample(range(24),20)
        return self.items('design',idx)

    def build_eval_env(self,env_num,split,seed,**kwargs):
        assert split=='valid_seen' and env_num==36
        return self.items('selection',range(36))

    def record(self,skill):
        rec=super().record(skill)
        if rec is not None:return rec
        plain=clean_empty(skill)
        if plain!=skill:
            # Upstream strips trailing whitespace when it appends the empty field.
            for path in sorted((self.folder/'members').glob('*.json')):
                row=json.loads(path.read_text())
                if inject_empty_slow_update_field(row['skill'])==skill:return row
        return None

    def rollout(self,env,skill,out_dir,**kwargs):
        out=Path(out_dir)
        split=env[0]['split']
        stage=out.parent.name
        if stage.startswith('step_'):tagpart='fast-'+stage[5:]
        elif stage.startswith('epoch_'):tagpart='slow-'+stage[6:]
        else:tagpart='initial'
        self.step=tagpart
        rec=self.record(skill)
        if rec is None:
            if split!='selection':raise RuntimeError('Unregistered skill in train evidence collection')
            tag=f'initial/{self.seed}/{self.slot}' if tagpart=='initial' else f'{self.arm}/{self.seed}/chain-{self.slot}/{tagpart}'
            result=self.harness.evaluate(tag,skill,mode='sequential')
            rec=dict(tag=tag,skill=skill,**{k:result[k] for k in ('design','selection','sources')})
            save(self.folder/'members'/(digest(skill)+'.json'),rec)
        rows=[]
        for item in env:
            family=self.harness.FAMILIES[item['index']%3]
            value=rec[split][item['index']]
            soft=(value+100)/10000
            assert 0<=soft<=1
            rows.append(dict(id=item['id'],task_type=family,task_description=item['task_description'],
                             hard=int(value>0),soft=soft,n_turns=2,
                             fail_reason='' if value>0 else 'Retained heuristic matched or underperformed the reference rule.'))
            if split=='design':
                src=rec['sources'][family]
                trace=[dict(step=1,action='Heuristic retained after two drafts:\n'+src[:1100],
                            env_feedback=f'Normalized improvement {value:+.3f}. Higher is better.')]
                save(out/'predictions'/item['id']/'conversation.json',trace)
        save(out/'adapter-results.json',rows)
        return rows

def run(seed,slot):
    native_root=ROOT/'opt-full'/f'seed-{seed}'/f'chain-{slot}'
    native_root.mkdir(parents=True,exist_ok=True)
    if (native_root/'history.json').exists():return
    starter=json.loads((ROOT/'starters.json').read_text())[slot]
    initial=native_root/'initial.md';initial.write_text(starter)
    native=native_root/'native'
    cfg=flatten_config(load_config(str(UPSTREAM/'configs/_base_/default.yaml')))
    cfg.update(env='constructive',out_root=str(native),skill_init=str(initial),seed=10*seed+slot,
               train_size=24,batch_size=12,num_epochs=3,accumulation=1,sel_env_num=36,
               analyst_workers=1,eval_test=False,use_gate=True,gate_metric='soft',use_meta_skill=True,
               use_slow_update=True,slow_update_samples=20,slow_update_gate_with_selection=True,
               optimizer_model='CS/DeepSeek-V4-Flash-FP8',target_model='CS/DeepSeek-V4-Flash-FP8',
               optimizer_backend='openai_compatible',target_backend='openai_compatible',model_backend='openai_compatible')
    save(native_root/'config.json',cfg)
    adapter=FullAdapter(seed,slot,native_root)
    with patch.object(backend,'_chat_messages_impl',adapter.chat):
        ReflACTTrainer(cfg,adapter).train()
    history=json.loads((native/'history.json').read_text())
    rows=[]
    incumbent=adapter.record(starter)
    def append(stage,action,cand):
        nonlocal incumbent
        candidate=adapter.record(cand) if cand is not None else None
        if action.startswith('accept'):
            if candidate is None:raise ValueError(f'Missing accepted source {stage}')
            incumbent=candidate
        rows.append(dict(step=len(rows),slot=slot,stage=stage,action=action,candidate=cand,
                         candidate_result=candidate,**incumbent))
    append('initial','initial',starter)
    for i,r in enumerate(history,1):
        p=native/'steps'/f'step_{i:04d}'/'candidate_skill.md'
        append(f'fast-{i}',r['action'],p.read_text() if p.exists() else None)
        if i in (4,6):
            d=native/'slow_update'/f'epoch_{i//2:02d}'
            result=json.loads((d/'slow_result.json').read_text())
            p=d/'candidate_skill.md'
            append(f'slow-{i//2}',result.get('action','skip'),p.read_text() if p.exists() else None)
    assert len(rows)==9
    save(native_root/'history.json',rows)

if __name__=='__main__':
    seed,slot=map(int,sys.argv[1:3])
    d=ROOT/'opt-full'/f'seed-{seed}'/f'chain-{slot}'
    d.mkdir(parents=True,exist_ok=True)
    with (d/'.train.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        run(seed,slot)
