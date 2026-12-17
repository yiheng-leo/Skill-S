"""Secondary EvoSkill formatting-only test. Never alters the registered experiment."""
from outer import *
from outer_summary import metrics
base='simple-36-3'
label='format-36-3'
class FormatEnv(Env):
    def __init__(self,s,slot):
        super().__init__('evo',s,'format',36,3,slot)
        self.orig=Env('evo',s,'simple',36,3,slot)
        self.orig_cfg=read(Q/f'runs/{s}/simple/evo/b36-k3/{slot}/et-config.json')
        assert self.orig_cfg['starter']==env.digest(skills['simple'])
    def llm(self,tag,prompt,system='Return only the requested response.',temperature=.7,max_tokens=2200):
        assert '/ops/' in tag
        end=tag.split('/ops/')[-1]
        ref=self.orig.key+'/'+self.orig_cfg['prefix']+'/ops/'+end
        n=int(env.digest(ref)[:7],16)
        if end.endswith('-propose'):
            files=json.loads(prompt.splitlines()[1])
            prompt+='\nFor output formatting, an edit must name one of these literal keys: '+json.dumps(list(files))+'. A create has a null target. Return a short valid JSON object. Use an array of strings for related_iterations.'
        elif end.endswith('-build'):
            room=int(re.search(r'Maximum file size including metadata: (\d+) characters',prompt)[1])
            prompt+='\nFormatting reminder. Aim below '+str(min(3500,int(.72*room)))+' characters so the whole document fits. Include the two --- lines and finish the document. Keep the existing literal name on edit.'
        else:raise ValueError(end)
        return call(self.key+'/'+tag,prompt,n,system,temperature,max_tokens,phase='operator-evo',kind='operator')
def fetch(s,l):
    result=read(Q/'scores'/f'{s}-{l}-evo.json')['rows']
    m=metrics([[r['scores']for r in result[k:k+3]]for k in (0,3,6)])
    t='simple' if l==base else 'format'
    c=Counter()
    for slot in range(3):
        for entry in read(Q/f'runs/{s}/{t}/evo/b36-k3/{slot}/final.json')['log']:
            c[entry.get('skipped','evaluated')]+=1
    return {k:m[k] for k in ('set','fixed','gain','held_set','held_gain','single_draw','failures')}|dict(slots=dict(c))
def check():
    for s in SEEDS:
        for slot in range(3):
            if not (Q/f'runs/{s}/simple/evo/b36-k3/{slot}/et-config.json').exists():continue
            h=FormatEnv(s,slot)
            for p in (D/'requests'/h.orig.key/h.orig_cfg['prefix']/'ops').glob('*.json'):
                r=read(p)['request']
                assert r['seed']==int(env.digest(str(p.relative_to(D/'requests').with_suffix('')))[:7],16)
                text=r['messages'][1]['content']
                if p.stem.endswith('-propose'):assert type(json.loads(text.splitlines()[1]))==dict
                elif p.stem.endswith('-build'):assert re.search(r'Maximum file size including metadata: (\d+) characters',text)
                else:raise ValueError(p.name)
def run():
    health();check()
    lock(D/'format-plan.json',dict(seeds=list(SEEDS),runner=env.digest(Path(__file__).read_text()),hash=stamp(),plan=
        'After inspecting two partial chains with multiple rejected file formats and wrong target names, check whether formatting assistance rescues EvoSkill. Same three seeds, simple starter, 3x12, same operator and implementation seed requests, no extra retries, same model, prompts add formatting reminders only. Charge all opportunities including invalid proposals. Report all original and new results separately. Primary is evaluated slots. Secondary is score, reimplementation gain and cost. No replacing the original or selecting the better version.'))
    while not (Q/'finished-simple-36-3.json').exists():
        time.sleep(180);health()
        with (D/'outer.lock').open('r')as f:
            try:fcntl.flock(f,fcntl.LOCK_SH|fcntl.LOCK_NB)
            except BlockingIOError:continue
            if not (Q/'finished-simple-36-3.json').exists():raise RuntimeError('Outer batch paused')
    check();connect()
    for s in SEEDS:
        docs=[]
        for j in range(3):
            h=FormatEnv(s,j)
            folder=Q/f'runs/{s}/format/evo/b36-k3/{j}'
            docs.append(et_runner.run(h,'evo',s,j,skills['simple'],folder,12))
            print('chain complete',s,j,flush=True)
        lock(path(s,label,'evo'),docs)
    for s in SEEDS:readout(s,label,'evo')
    z={s:{l:fetch(s,l)for l in (base,label)}for s in SEEDS}
    write(D/'format-result.json',z);print(z)
if __name__=='__main__':
    if '--check' in sys.argv:check()
    else:
        with (D/'formatter.lock').open('a')as f:
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);run()

