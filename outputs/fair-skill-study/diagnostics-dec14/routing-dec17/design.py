"""Decisions shared by both methods. Importing this module makes no model requests."""
import os,sys,time,hashlib,json
from pathlib import Path
for var in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS','NUMEXPR_NUM_THREADS']:
    os.environ[var]='1'
os.umask(0o077)
ROOT=Path(__file__).resolve().parent
DI=ROOT.parent
sys.path[:0]=[str(DI/'followup-dec16'),str(DI/'abc-dec15'),str(DI)]
import trial as base
from trial import c,env
from backend import _lock_file
read=c.read
write=c.write
digest=env.digest
sha=c.sha
F=('tsp','cvrp')
SEEDS=(91801,91802,91803)
STARTS=('simple','detailed')
H=20
REPS=3
CAP=189
LIMIT=24000
CODE_MAX=2200
PROPOSE=2400
PANEL_KEY='routing-H20-two-starters-20261217-v1'
SPLITS={name:[item for item in data if item['family'] in F]for name,data in env.CASES.items()}
TASK={f:base.interface(True)[f]for f in F}
CONTRACT=env.evaluation.CONTRACT
CASES={name:{f:[x for x in cases if x['family']==f]for f in F}for name,cases in SPLITS.items()}
# A previously unused key. The family-specific seed generator is unchanged.
TEST=[v for v in c.assess.make_panel(env.benchmarks,panel_key=PANEL_KEY) if v['family'] in F]
CASES['test']={f:[x for x in TEST if x['family']==f]for f in F}
REFERENCES={p:{f:[env.evaluation.reference_cost(z) for z in xs]for f,xs in row.items()}for p,row in CASES.items()}
HEADINGS=['Summary / Guidance','Applicable Scenarios','Decision Logic','Workflow','Tips / Knowledge']
def form(*sections):
    assert len(sections)==len(HEADINGS)
    return '\n\n'.join(f'## {k}\n{v}' for k,v in zip(HEADINGS,sections))
SIMPLE=form(
    'Take a feasible action with low immediate cost.',
    'Use this guidance when choosing one step at a time.',
    'If two options are close, prefer the one that leaves more useful choices for the remaining work.',
    'Check feasibility, compare available actions and return one valid decision.',
    'Only use visible information. Check that the decision is valid at the beginning and end.')
DETAILED=form(
    'Compare possible first actions by estimating the cost of finishing the visible work. Execute only the chosen first action. Recompute when the state changes.',
    'Use a full simulation if all pending work is visible. If capacity limits what you can see, simulate from the depot, where loading starts at full capacity. On a partially completed trip the candidate list may hide customers.',
    'The cheapest first step can leave an expensive sequence. Estimate each complete route using actual distances, count the first edge once and include its final closure. When capacity hides pending work away from the depot, use the nearest feasible customer instead of assuming the visible list is complete.',
    '''Treat this pseudocode as a starting point. You may refine specific decisions while preserving the guiding principle.
With demands and current different from depot, choose the nearest feasible customer, breaking ties by smaller ID.
Otherwise, for each visible candidate j:
    Copy the remaining customer IDs and remove j from this copy.
    Start at j with cost distances[current][j].
    With demand constraints, set full to capacity_left and subtract demands[j] from remaining load.
    While the copy is not empty:
        Find all feasible remaining customers, or all of them if there is no load limit.
        If none fits, add the distance to the depot, return there, reload and continue without discarding the pending customers.
        Otherwise select the nearest feasible remaining customer and break ties by smaller ID.
        Add the travel distance, move, update remaining capacity when applicable, and remove that customer.
    Include the final distance back to depot in this candidate's cost.
Return the candidate with lowest predicted cost, breaking ties by smaller ID.''',
    'Keep the input tuples immutable. Make separate simulation state for each candidate. Never invent invisible customers or include a return twice.')
START={'simple':SIMPLE,'detailed':DETAILED}
OPS={
'CS':'''Identify instances where the current skill set performs poorly. Analyze why the existing skills struggle and develop a new skill that addresses these weaknesses through a different decision-making strategy.

Focus on discovering knowledge or strategies that are missing from the current skill set. The new skill may sacrifice performance on instances already well covered by other skills.''',
'LS':'''Analyze the given skill and its evaluation feedback. Identify weaknesses, ambiguities, or limitations in its current guidance, decision logic, and workflow.

Develop an improved version of the skill while preserving its core design philosophy and existing strengths. Explain the underlying reasoning through the knowledge contained in the skill.''',
'LR':'''The given skill has demonstrated relatively strong performance. Analyze its evaluation feedback and identify one specific decision, condition, or piece of knowledge that could be improved.

Refine this particular aspect while preserving the remaining effective components of the skill. Avoid unnecessary modifications to unrelated parts.''',
'SYN':'''Compare the two provided skills and their evaluation feedback. Although one skill performs better overall, the other may have advantages on particular instances.

Analyze the underlying reasons for their performance differences. Identify useful knowledge from both skills and synthesize a new skill that incorporates their complementary strengths.

Develop a coherent decision-making strategy rather than simply concatenating the two skills.'''}
FORMAT=('Keep a single reusable document with these five sections in order: '+', '.join(HEADINGS)+
    '. Put general guidance first. Explain when it applies, why decisions work, how to implement them, and useful knowledge learned from experience. Task-specific tips, problem names, formulas and pseudocode are allowed. Avoid complete Python functions. '
    'There are no required sections by task. Do not include benchmark outcomes, instance IDs or references to the training process. The complete document safety limit is 24000 characters.')
CONTEXT=('A fresh implementation agent receives the skill plus one interface at a time. It has 20 sequential code drafts per task and receives the previous draft and its design feedback. The retained program is chosen by fewest invalid design cases then highest design mean. A score of zero matches the reference. Higher is better. Invalid results score -100.\n'+'\n'.join(TASK.values())+'\n'+CONTRACT+'\n'+FORMAT)
def verif():
    from collections import Counter
    assert __debug__ and H==20 and REPS==3 and CAP==3*(1+2*21+20)==3*(3+20*3)
    c.opt.pinned.check_inputs()
    assert all(len(CASES[p][f])==n for p,n in [('design',28),('selection',12),('test',40)]for f in F)
    assert all(v['family']==F[i%2]for a in SPLITS.values() for i,v in enumerate(a))
    assert set(Counter((z['family'],z['group'],z['size'])for z in TEST).values())=={10}
    ids=[digest([z['coordinates'],z.get('demands'),z.get('capacity')])for row in CASES.values() for xs in row.values()for z in xs]
    assert len(set(ids))==160
    assert all(all(d.count('## '+h)==1 for h in HEADINGS) for d in START.values())
    return dict(seeds=list(SEEDS),starters=START,families=list(F),train=digest(SPLITS),test=digest(TEST),interfaces=TASK,
          schema=FORMAT,operators=OPS,model=env.MODEL,skillopt=c.opt.pinned.REVISION,
          provider=c.sha(Path(c.cityu.__file__)),evaluator=c.sha(Path(env.evaluation.__file__)),
          code={n:sha(ROOT/n)for n in ['design.py','protocol.md','inner20.py','worker.mjs']},
          shared={p.name:sha(p) for p in [DI/'inner.py',DI/'opt_runner.py',DI.parent/'native_baseline.py',DI.parent/'fair_shared.py']})
def seal(target,obj):
    p=Path(target)
    p.parent.mkdir(parents=True,exist_ok=True)
    with _lock_file(ROOT/'.seal.lock'):
        if p.exists():
            if read(p)!=obj: raise RuntimeError('Frozen inputs differ: '+str(p))
        else:write(p,obj)
    return obj
def home(seed,start):
    assert seed in SEEDS and start in STARTS
    return ROOT/'runs'/str(seed)/start

