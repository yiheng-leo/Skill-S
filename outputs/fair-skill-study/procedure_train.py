"""Skill-S CS/LS with an algorithm design review before each text proposal."""
import argparse
from statistics import fmean

from skills_train import ROOT, FAMILIES, train, design_evidence, envelope

REVIEW = """You are the research analyst for an evolutionary search for a complementary set of transferable skills. A separate author will read your technical memo. Use the real interfaces and evidence provided. Identify an established algorithmic idea from your own knowledge, derive its exact executable decision logic, and say how to express it faithfully within the observable state and one-step interface. Check for unavailable information, degeneracies, invalid returns and excessive computation. You may consider several alternatives but recommend one. Never claim a performance result you did not observe. Keep the memo under 450 words."""
AUTHOR = """Write a single standalone design skill for a fresh agent implementing constructive heuristics. Return only the skill in clear English. Make it operational: name the algorithmic idea, specify when to apply it, define its quantities and signs, give bounded pseudocode and a deterministic fallback. Keep essential numerical details a new implementation needs. Use one organizing principle driven by available state. Include a concrete application if it clarifies that principle. Avoid a section per benchmark, full Python source, experiment identifiers, references to other candidates, and unsupported claims. A fresh agent receives just this text and one problem interface. Aim for 250–550 words."""


def propose(env, tag, generation, slot, old):
    cases = env.CASES['design']
    ranked = sorted(old, key=lambda m: m['individual'], reverse=True)
    op = 'CS' if slot == 1 or (slot == 2 and generation % 2) else 'LS'
    if op == 'LS':
        parent = ranked[0] if slot == 0 else ranked[1 + generation // 2 % 2]
        peers = [parent]
        intent = ('Local search. Find a concrete change to the existing procedure that preserves '
                  'its useful actions while repairing an observed failure or ambiguity. '
                  'Extract any stronger algorithm the implementation discovered and make it reproducible.')
    else:
        peers = ranked
        intent = ('Complementary search. Look for a substantially different algorithmic mechanism. '
                  'Choose an area where it can make a meaningful improvement over the current team, '
                  'even if this is a hard problem for the reference. Consider a known constructive '
                  'algorithm beyond changes to coefficients and tie breaking. Choose the target from evidence.')
        if slot == 2:
            intent += ' Explore a distinct, more computationally ambitious approach that still fits the action interface.'
    inputs = [intent, 'Available interfaces (a different program is generated for each):',
              *env.evaluation.TASKS.values(), env.evaluation.CONTRACT,
              design_evidence(ranked,cases), 'Zero matches the reference. -100 means invalid.']
    best = envelope(ranked,'design')
    for f in FAMILIES:
        ix = [i for i,c in enumerate(cases) if c['family'] == f]
        inputs.append(f'{f}: team design mean {fmean(best[i] for i in ix):+.2f}, '
                      f'lowest four scores {sorted(round(best[i],2) for i in ix)[:4]}')
    for m in peers:
        inputs.append(m['id']+' skill: '+m['skill'])
        for f in FAMILIES:
            code = m['sources'][f]
            if len(code)>2600:
                code=code[:1500]+'\n[excerpt omitted]\n'+code[-1050:]
            inputs.append(f'{f} retained program: {code}\nDraft errors: {m["errors"][f]}')
    prompt='\n\n'.join(inputs)
    memo=env.llm(tag+'/review',prompt,system=REVIEW,temperature=.45,max_tokens=1100)
    text=env.llm(tag+'/propose',prompt+'\nResearch memo:\n'+memo,
                 system=AUTHOR,temperature=.3,max_tokens=1300)
    return op,[m['id'] for m in peers],text.strip()


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('seed',type=int)
    args=cli.parse_args()
    import fair_shared as env
    train(args.seed,env,ROOT/'procedure'/f'seed-{args.seed}',protocol='procedure-csls-v1',
          arm='fair-procedure',proposer=propose)
