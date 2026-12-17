"""Replay the original Skill-S search decisions without running any heuristic or contacting a model.

Use --project PATH_TO_SKILL_S with --archive PATH_TO_SMOKE_COMPARE to override the
default data location. Reads inputs only. Every card is rebuilt from the source-design
trials and independently compared against its three drafts and sixteen measured gaps.
"""
import argparse
import ast
from collections import Counter
import json
from math import isclose
from pathlib import Path
import random
from statistics import fmean
import sys
from tempfile import TemporaryDirectory


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def confirm_excerpt(excerpt, source):
    if excerpt is None:
        return
    require(isinstance(excerpt, str) and bool(excerpt.strip()), 'Empty code excerpt')
    # Check membership in this exact draft's normalized AST, without executing it.
    prefix = excerpt.removesuffix('…')
    tree = ast.parse(source)
    for item in ast.walk(tree):
        if isinstance(item, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Return)):
            statement = ' '.join(ast.unparse(item).split())
            if statement.startswith(prefix) and (statement == prefix or excerpt.endswith('…')):
                return
    raise ValueError(f'Code excerpt inconsistent with draft: {excerpt!r}')


def verify_cards(directory, family_runs, card_tools, stats):
    design_only = {f: [{'design_trials': r['design_trials']} for r in runs] for f, runs in family_runs.items()}
    cards = card_tools.build_cards(design_only)
    require(cards == card_tools.build_cards(family_runs), f'Card depends on non-design inputs at {directory}')
    require(len(cards) == 6, f'Wrong number of cards at {directory}')
    rendered = card_tools.render_cards(cards)
    require(isinstance(rendered, str) and rendered.strip(), 'Empty parent evidence')
    for card in cards:
        f = card['family']
        i = card['search']
        tag = f'{f.upper()} search {i}'
        require(rendered.count(tag) == 1, f'Bad card label at {directory}: {tag}')
        r = family_runs[f][i-1]
        trials = r['design_trials']
        stats['cards'] += 1
        require(len(trials) == len(card['drafts']) == 3, 'Expected three drafts')
        ok = []
        for n, (t, summary) in enumerate(zip(trials, card['drafts'], strict=True)):
            gaps = t['gaps']
            nvalid = len([v for v in gaps if v is not None])
            require(len(gaps) == card['case_count'] == 16 and summary['valid_cases'] == nvalid,
                    f'{directory}/{tag}: invalid case count')
            require(summary['mean_gap'] == t['loss'], f'{directory}/{tag}: draft mean changed')
            if t['loss'] is not None:
                require(nvalid == 16 and isclose(fmean(gaps), summary['mean_gap'], abs_tol=1e-9), 'Incorrect mean')
                ok.append(n)
        best = min(ok, key=lambda n: fmean(trials[n]['gaps'])) if ok else None
        winner = best+1 if best is not None else None
        require(card['retained_draft'] == winner, f'{directory}/{tag}: wrong retained draft')
        require((trials[best]['source'] if best is not None else None) == r['source'], 'Archived design winner mismatch')
        if len(ok) < 3:
            stats['cards_with_an_invalid_draft'] += 1
        if best is None:
            stats['all_invalid_cards'] += 1
            require(not card['comparison'] and not card['largest_retained_gaps'], 'Fabricated evidence for failed search')
            continue
        scores = trials[best]['gaps']
        hard = sorted(enumerate(scores, 1), key=lambda entry: -entry[1])[:2]
        require(card['largest_retained_gaps'] == [list(v) for v in hard], 'Wrong hard-case information')
        compare = card['comparison']
        a, b = compare['before_draft']-1, compare['after_draft']-1
        require(0 <= a < 3 and 0 <= b < 3 and a != b, 'Invalid draft pair')
        for key, n in [('before_excerpt', a), ('after_excerpt', b)]:
            confirm_excerpt(compare[key], trials[n]['source'])
        if not compare['before_excerpt'] and not compare['after_excerpt']:
            stats['comparisons_without_excerpts'] += 1
        if a in ok and b in ok:
            diffs = [y-x for x,y in zip(trials[a]['gaps'], trials[b]['gaps'],strict=True)]
            counts = Counter('lower' if v < -1e-8 else 'higher' if v > 1e-8 else 'tied' for v in diffs)
            for key in ('lower','higher','tied'):
                require(compare[key] == counts[key], 'Wrong per-case comparison count')
            stats['paired_comparisons'] += 1
            stats['mixed_tradeoffs'] += bool(counts['lower'] and counts['higher'])
        else:
            require(all(key not in compare for key in ('lower','higher','tied')), 'Fabricated coverage for invalid draft')
    return cards


def replay(project, archive):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(project/'src'))
    from skill_s import experience_cards, matched_search
    data = read(archive/'protocol.json')
    manifest = read(archive/'data-manifest.json')
    design_data = {k: manifest['instances'][k] for k in ('design','selection')}
    design_refs = {k: manifest['reference_objectives'][k] for k in ('design','selection')}
    stats = Counter()
    for j,seed in enumerate(data['repeat_seeds'], start=1):
        repeat = archive/f'repeat-{j}'/'skills'
        check_initial_transition(matched_search,repeat,seed,design_data,design_refs,stats)
        pop,history = [],[]
        for g in range(4):
            children = []
            for slot in range(10):
                name = f'g{g:03}-s{slot:03}'
                directory = repeat/'members'/name
                member = read(directory/'member.json')
                def rng():
                    return random.Random(f'{seed}:operator:{g}:{slot}')
                op,parents,prompt = matched_search._parent_prompt(pop,slot,rng())
                request = read(directory/'proposal.json')['request']
                issued = [v['content'] for v in request['messages'] if v['role']=='user']
                require(issued == [prompt] and (op,parents) == (member['operator'],member['parents']),
                        f'No-card request or lineage differs at {directory}')
                stats[f'original_{op}_prompts'] += 1
                family_runs = {f:[read(directory/f/f'replica-{n}'/'result.json') for n in range(3)]
                               for f in ('tsp','cvrp')}
                cards = verify_cards(directory, family_runs, experience_cards, stats)
                for f,runs in family_runs.items():
                    means = [None if None in col else fmean(col)
                             for col in zip(*(r['selection_gaps'] for r in runs),strict=True)]
                    require(means == member['selection_gaps'][f], f'Profile mismatch: {directory}')
                verify_cards_prompt(matched_search, experience_cards, pop, slot, rng, op, parents, prompt, stats)
                children.append({**member,'experience_cards':cards})
            pop,coverage = matched_search._select(pop+children)
            record = dict(generation=g,survivors=[m['id'] for m in pop],missing=coverage.count(None),
                          mean_gap=None if None in coverage else fmean(coverage))
            require(record==read(repeat/f'generation-{g}.json'), f'Selection mismatch at repeat {j}, generation {g}')
            history.append(record)
            stats['generation_selections'] += 1
        freeze = dict(slots=[dict(id=m['id'],skill=m['skill']) for m in pop],history=history)
        require(freeze==read(repeat/'freeze.json'), f'Freeze mismatch: repeat {j}')
        stats['exact_frozen_sets'] += 1
    return dict(stats)


class FirstProposal(Exception):
    pass


def check_initial_transition(search, archived, seed, data, refs, stats):
    """Run the new search entry point up to its first LS/CS provider call in both modes."""
    requests = []
    class StopClient:
        def model(self, prompt, path, kind):
            requests.append(prompt)
            require(path.parent.name=='g001-s000' and kind=='skill', 'Unexpected first paid request')
            raise FirstProposal()
    def no_evaluation(*args):
        raise RuntimeError('A shared, archived generation-zero evaluation was repeated')
    with TemporaryDirectory() as tmp:
        for enabled in (False,True):
            folder = Path(tmp)/str(enabled)
            try:
                search.train(folder,StopClient(),data,refs,seed,execute=no_evaluation,
                             experience_cards=enabled,initial_members=archived/'members')
            except FirstProposal:
                pass
            else:
                raise RuntimeError('Missing first proposal after generation zero')
            require(read(folder/'generation-0.json')==read(archived/'generation-0.json'), 'G0 survivors changed')
            for stored in sorted((folder/'members').glob('g000-*/member.json')):
                member = read(stored)
                evidence = member.pop('experience_cards',None)
                require(member==read(archived/'members'/stored.parent.name/'member.json'),'G0 member changed')
                require((len(evidence)==6) if enabled else (evidence is None),'G0 parent evidence mismatch')
    issued = read(archived/'members/g001-s000/proposal.json')['request']['messages'][-1]['content']
    require(len(requests)==2 and requests[0]==issued and requests[1]!=issued, 'G1 first prompt mismatch')
    stats['actual_shared_generation0_transitions'] += 2


def verify_cards_prompt(search, card_tools, pop, slot, rng, op, parents, prompt, stats):
    variant_op, variant_parents, variant_prompt = search._parent_prompt(pop,slot,rng(),experience_cards=True)
    require((variant_op,variant_parents)==(op,parents), 'Cards changed the operator or parents for a matched population')
    if not parents:
        require(prompt==variant_prompt, 'Generation-zero prompt diverged')
        return
    require(prompt!=variant_prompt, 'Missing evidence in cards-enabled proposal')
    for p in parents:
        evidence = next(m['experience_cards'] for m in pop if m['id']==p)
        require(card_tools.render_cards(evidence) in variant_prompt, f'Parent evidence missing for {p}')
    stats['verified_cards_prompts_on_archived_parents'] += 1


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--archive',type=Path)
    args=ap.parse_args()
    path=args.project.resolve()
    print(json.dumps(replay(path, args.archive or path/'runs'/'smoke-compare'),indent=2))
