"""Three alternative ways to write a single skill. No task-specific document slots.
This module does not contact an LLM on import. All training goes through the shared evaluator.
"""
from types import SimpleNamespace
from statistics import fmean
from pathlib import Path
import sys, re
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'abc-dec15'))
import core as c
from core import st, env
import numpy as np

SYSTEM="""Write ONE self-contained skill for a second agent that implements a deterministic constructive heuristic. Return the complete revised skill as plain English, including precise pseudocode if helpful. Your answer itself is passed to the agent. Do not include a rationale about the experiment, JSON edits, source code, historical scores, seed IDs or instructions addressed to a trainer. Aim for 300-600 words and make every paragraph useful.
The agent sees the skill plus one interface at a time. Organize by observable properties of a decision, without a section per benchmark. Use conditions only on information the interface exposes. Explain why the policy works, how to compute the choice, what to do on a boundary case and which behavior to preserve when revising. Resolve ambiguity in ordering, ties, direction, valid actions and termination. Use the given function contract literally, including immutable inputs and finite outputs. State the safe default for a degenerate state. Avoid unbounded searches. A reusable idea can apply differently when you see all remaining work, when a resource can reset, or when future arrivals are hidden. Specific algorithms may be named. State a complete decision rule, not a menu of alternatives."""

PRIOR=('If the first action is cheap but the total solution is poor, compare complete consequences before committing. For visible remaining work, consider several feasible first actions, tentatively finish the work with a cheap deterministic policy including the terminal cost, compare total predicted objective and implement just the chosen first action. Decide when this is worth doing, when to recompute and how to keep the computation affordable. Do not invent unobserved work. For incomplete visibility, use the effect on the remaining options and guard against needless irreversible costs. You may replace this mechanism with one you expect to work better. Communicate the underlying tradeoff and precise steps so the implementation is repeatable.')

def standalone(raw,parent):
    # No rejection for mentioning an interface, using a heading or exceeding a word target.
    z=raw.strip()
    if z.startswith('\x60\x60\x60') and z.endswith('\x60\x60\x60') and '\n' in z:
        z=z.split('\n',1)[1][:-3].strip()
    return z or parent

def clean(p):
    p=p.replace("The full revised document must contain 350 to 4400 characters. You may replace the entire numbered text in one edit. Keep the new skill reusable.", "Keep the new skill reusable.")
    p=p.replace("Use A as the edit base. A whole-range replacement is allowed.", "Use A as the starting point.")
    p=p.replace("Name which decision in reason. ","").replace("Explain the difference between stronger A and weaker B in reason.", "Consider the difference between stronger A and weaker B.")
    p=p.replace("Return your reason and changes as JSON.", "").replace("Return the edits as JSON.","")
    p=p.replace("Starting text to edit:", "Starting skill:").replace("A to edit:", "A to improve:")
    p=re.sub(r'(?m)^[0-9]+ \| ', '', p).rstrip()
    return p

def family_index(branch, seed, i, h, archive, prompt):
    # Preserve any interface targeted by the original operator. Otherwise, identify
    # the worst-covered part of the *design* panel, including discarded candidates
    # only as possible donors, never as current members.
    for k,f in enumerate(st.F):
        if 'Focus interface:\n'+h.evaluation.TASKS[f] in prompt:
            return k
    members=branch or [archive[0]]
    x=np.array([v['observations']for v in members])[:,:,:84]
    floor=x.min(1).max(0)
    return min(range(3),key=lambda k:(float(floor[k::3].mean()),(k+seed+i)%3))

def evidence(h,seed,i,old,members,prompt):
    # No sibling feedback between proposals in the same generation.
    hist=members[:max(1,3*(i//3))]
    branch=old or [members[0]]
    assert set(m['id']for m in branch)<=set(m['id']for m in hist)
    k=family_index(old,seed,i,h,hist,prompt)
    f=st.F[k]
    scores=lambda m: np.asarray(m['observations'],dtype=float)[:,:84][:,k::3]
    current=np.stack([scores(m)for m in branch])
    floor=current.min(1).max(0)
    # Focus on eight cases with the lowest max-min score, even if all programs work.
    low=np.argsort(floor,kind='stable')[:8]
    def merit(m):
        v=scores(m)
        return (int(np.all(v>-100)),float(v.min(0)[low].mean()),float(v.mean()))
    donor=max(hist,key=merit)
    a=scores(donor)
    j=int(np.argmin(a[:,low].mean(1)))  # show the less lucky implementation
    code=donor['examples'][f][j][:1500]
    obs=[f'{f} design evidence. Among the 28 cases, the eight lowest scores after taking each live skill’s weaker implementation and then the best skill yield this mean: {floor[low].mean():+.2f}.',
         f'In the past candidate pool, a skill with strong repeatable behavior on these cases had means {a[0,low].mean():+.2f} and {a[1,low].mean():+.2f} there. Its weaker implementation is shown below as data. It could still be poor. Use its ideas only when appropriate.',
         code if code.strip() else '(No valid source recovered.)']
    for u,g in enumerate(branch):
        v=current[u]
        obs.append(f"{g['id']} means on those same eight: {v[0,low].mean():+.2f} and {v[1,low].mean():+.2f}.")
    diagnosis=PRIOR
    if h.variant=='prior': return diagnosis
    obs.append(diagnosis)
    obs.append('Strengthen the common decision first if the current policy is losing to the reference. Otherwise target a repeatable gap. Preserve discoveries that already help other cases. Do not copy source code or include numerical training outcomes.')
    return '\n'.join(obs)

class Env(c.x.Env):
    def __init__(self,s,variant,budget=36):
        super().__init__('set',s,'simple',budget,3,0)
        assert variant in ('rewrite','prior','transfer')
        self.variant=variant
        self.seed_key=self.key
        self.key=f'ops/{variant}/{s}/0'
        self.run_key=self.run_key+'-'+variant
        self.context=None
    def llm(self,tag,prompt,system=None,temperature=.45,max_tokens=950):
        assert self.context and temperature==.45 and max_tokens==950
        seed,i,old,members=self.context
        assert seed==self.s and tag==f'set/{self.s}/{i:02d}/propose'
        p=clean(prompt)
        if self.variant in ('prior','transfer'):
            p+='\n\nAdditional design evidence and optional strategy:\n'+evidence(self,seed,i,old,members,prompt)
        p+='\n\nReturn only the complete, updated, standalone skill.'
        num=int(env.digest(self.seed_key+'/'+tag)[:7],16)
        return c.inner.call(self.key+'/'+tag,p,num,SYSTEM,temperature,1680,phase='operator-set',kind='operator')

# Reuse the exact four operators, their parent draws, the inner loop and the
# survivor rule. Only the proposal output and (in prior and transfer) the extra guidance change.
_mod=SimpleNamespace(SYSTEM=SYSTEM,parse=standalone)
_raw=st._bind(st._candidate,
             _grow=st._bind(st._grow,mechanism=_mod),
             _lace=st._bind(st._lace,mechanism=_mod),
             _author=st._bind(st._author,SYSTEM=SYSTEM,parse=standalone))
def candidate(h,tag,seed,starter,i,previous,members):
    h.context=(seed,i,previous,members)
    try:
        return _raw(h,tag,seed,starter,i,previous,members)
    finally:
        h.context=None
run=st._bind(st.run,_candidate=candidate)

