"""Use only native SkillOpt training artifacts to choose a complementary set of three skills."""
import hashlib
import itertools
import json
import os
import re
import statistics
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MIN_GAIN = 0.15
VIEW_NAMES = ['selection_retained', 'design_draft_1', 'design_draft_2']
EMPTY_BLOCK = re.compile(r'<!-- SLOW_UPDATE_START -->\s*<!-- SLOW_UPDATE_END -->')


def canonical(skill):
    return EMPTY_BLOCK.sub('', skill).strip()


def text_id(skill):
    return hashlib.sha256(canonical(skill).encode()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f'.{os.getpid()}.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False))
    tmp.replace(path)


@dataclass
class Candidate:
    skill: str
    tag: str
    views: tuple
    evaluated_ns: int
    id: str

    @classmethod
    def load(cls, record, timestamp):
        trials = record['trials']
        views = [record['selection']]
        for j in range(2):
            views.append([trials[family][j]['design'][i] for i in range(28) for family in ('tsp','cvrp','bp')])
        assert [len(v) for v in views] == [36,84,84]
        return cls(record['skill'], record['tag'], tuple(views), timestamp, text_id(record['skill']))


def read_native(seed):
    root = ROOT/'skillopt'/f'seed-{seed}'
    native = []
    proposed = []
    for slot in range(3):
        chain = root/f'chain-{slot}'
        members = {}
        for path in (chain/'members').glob('*.json'):
            candidate = Candidate.load(read(path), path.stat().st_mtime_ns)
            proposed.append(candidate)
            members[candidate.tag] = candidate
        final = read(chain/'final.json')
        member = members[final['tag']]
        baseline = Candidate.load(final, member.evaluated_ns)
        assert baseline.id == member.id
        native.append(baseline)
    assert len(set(c.id for c in native)) == 3
    proposed.sort(key=lambda c: (c.evaluated_ns,c.tag))
    # Preserve the native deployment text (including any empty protected block).
    by_id = {c.id: c for c in native}
    for c in proposed:
        by_id.setdefault(c.id,c)
    candidates = sorted(by_id.values(), key=lambda c: (c.evaluated_ns,c.tag))
    return native, candidates, len(proposed)


def scores(trio):
    return tuple(statistics.fmean(map(max,zip(*(c.views[i] for c in trio),strict=True))) for i in range(3))


def describe(trio, native):
    return [dict(slot=i, skill=c.skill, tag=c.tag, text_id=c.id,
                 shared_native_slot=next((j for j,b in enumerate(native) if c.skill == b.skill),None))
            for i,c in enumerate(trio)]


def select(seed, output_root=None):
    native, pool, n_records = read_native(seed)
    selected = native.copy()
    start = scores(native)
    steps = []
    for _ in range(3):
        current = scores(selected)
        best = None
        for i in range(3):
            for candidate in pool:
                if candidate.id in {c.id for c in selected}:
                    continue
                trial = selected.copy()
                trial[i] = candidate
                values = scores(trial)
                gains = [a-b for a,b in zip(values, current,strict=True)]
                if min(gains) < MIN_GAIN:
                    continue
                key = (min(gains), statistics.fmean(gains), -candidate.evaluated_ns, -i)
                if best is None or key > best[0]:
                    best = key, i, candidate, gains, values
        if best is None:
            break
        _, slot, chosen, gains, values = best
        steps.append(dict(slot=slot, removed=selected[slot].tag, added=chosen.tag, gains=gains, after=values))
        selected[slot] = chosen
    # Unchanged native identities retain their original slots, including if a
    # native document was removed and then reintroduced in a different slot.
    fixed = {c.id: i for i,c in enumerate(native)}
    final = [None]*3
    pending = []
    for i,c in enumerate(selected):
        if c.id in fixed:
            final[fixed[c.id]] = c
        else:
            pending.append((i,c))
    for i,c in sorted(pending, key=lambda p: final[p[0]] is not None):
        j = i if final[i] is None else final.index(None)
        final[j] = c
    assert {c.id for c in selected} == {c.id for c in final}
    output = (ROOT/'hybrid' if output_root is None else Path(output_root))/f'seed-{seed}'
    write(output/'final.json', dict(seed=seed, docs=describe(final,native), native_docs=describe(native,native),
          train_model_calls_extra=0, train_tokens_extra=0, archives_evaluated=n_records,
          unique_texts=len(pool), view_order=VIEW_NAMES, before=start, after=scores(final),
          min_gain_per_view_per_swap=MIN_GAIN, accepted_swaps=steps))
    # An exhaustive fit to the development selection panel; separate from the
    # conservative set subsequently deployed. Ties use earlier evaluated texts.
    def selection_score(trio):
        return statistics.fmean(map(max,zip(*(c.views[0] for c in trio),strict=True)))
    exact = max(itertools.combinations(pool,3),key=selection_score)
    write(output/'selection_only.json', dict(seed=seed, docs=describe(exact,native),
          scores=scores(exact),view_order=VIEW_NAMES, purpose='exploratory exact selection-only portfolio'))
    print(seed,'native',tuple(round(x,3) for x in start),'chosen',tuple(round(x,3) for x in scores(final)),
          'swaps',[(s['slot'],s['added']) for s in steps], 'exact selection',round(selection_score(exact),3),
          'raw/unique candidates',n_records,len(pool))


if __name__ == '__main__':
    for seed in (101,102,103):
        select(seed)
