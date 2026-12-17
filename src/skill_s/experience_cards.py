"""Summarize independent Skill-S searches using only their recorded design trials."""
import ast
from difflib import SequenceMatcher
import json
from math import isclose, isfinite
import re
from statistics import fmean

FAMILIES = ("tsp", "cvrp")
SEARCHES = 3
DRAFTS = 3
CASES = 16
CASE_TOLERANCE = 1e-8  # percentage points

# Prefer decision expressions to bookkeeping when a revision rewrites a long program.
DECISION_TERMS = re.compile(r"score|priority|regret|penalt|weight|distance|cost|demand|capacity|best|argmin|min\(")


def _short(text, limit):
    compact = " ".join(str(text).split())
    return compact if len(compact) <= limit else compact[:limit - 1] + "…"


def _expressions(source):
    """Extract scored source expressions without executing code or copying its comments."""
    try:
        tree = ast.parse(source)
    except (ValueError, SyntaxError, RecursionError):
        return []
    types = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Return)
    statements = sorted((n for n in ast.walk(tree) if isinstance(n, types)), key=lambda n: n.lineno)
    return [ast.unparse(n) for n in statements]


def _excerpt(expressions):
    """Pick one relevant expression and mark long excerpts explicitly."""
    if not expressions:
        return None
    chosen = max(expressions, key=lambda line: (
        bool(DECISION_TERMS.search(line)) and any(op in line for op in (" + ", " - ", " * ", " / ", "min(", "max(")),
        bool(DECISION_TERMS.search(line)),
        line.startswith("return "),
    ))
    return _short(chosen, 140)


def _changes(before, after):
    a, b = _expressions(before), _expressions(after)
    removed, added = [], []
    for kind, i, j, k, l in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if kind != "equal":
            removed.extend(a[i:j])
            added.extend(b[k:l])
    return {"before_excerpt": _excerpt(removed), "after_excerpt": _excerpt(added)}


def _draft_summary(trial):
    values = trial["gaps"]
    if len(values) != CASES or any(x is not None and not isfinite(x) for x in values):
        raise ValueError(f"Expected {CASES} finite or missing design case gaps")
    loss = trial["loss"]
    valid = sum(x is not None for x in values)
    if loss is None:
        return {"mean_gap": None, "valid_cases": valid, "error": _short(trial["feedback"], 95)}
    if valid != CASES or not isfinite(loss) or not isclose(loss, fmean(values), abs_tol=1e-9):
        raise ValueError("Draft loss does not match its design case gaps")
    return {"mean_gap": loss, "valid_cases": valid}


def _card(family, search, trials):
    if len(trials) != DRAFTS:
        raise ValueError(f"Expected {DRAFTS} draft records per design search")
    drafts = [_draft_summary(t) for t in trials]
    valid = [i for i, d in enumerate(drafts) if d["mean_gap"] is not None]
    card = {"family": family, "search": search, "case_count": CASES, "drafts": drafts,
            "retained_draft": None, "comparison": None, "largest_retained_gaps": []}
    if not valid:
        return card
    best = min(valid, key=lambda i: drafts[i]["mean_gap"])
    card["retained_draft"] = best + 1
    gaps = trials[best]["gaps"]
    hardest = sorted(range(CASES), key=lambda i: -gaps[i])[:2]
    card["largest_retained_gaps"] = [[i+1, gaps[i]] for i in hardest]
    # Compare the initial valid draft to the retained draft. If the first remained
    # best, compare it with the last valid challenger instead to retain failures.
    if len(valid) >= 2:
        start, end = valid[0], best if best != valid[0] else valid[-1]
    else:
        start, end = (0, best) if best else (0, DRAFTS - 1)
    changed = _changes(trials[start]["source"], trials[end]["source"])
    comparison = {"before_draft": start+1, "after_draft": end+1, **changed}
    if start in valid and end in valid:
        delta = [new-old for old, new in zip(trials[start]["gaps"], trials[end]["gaps"])]
        better = sum(d < -CASE_TOLERANCE for d in delta)
        worse = sum(d > CASE_TOLERANCE for d in delta)
        comparison.update(lower=better, higher=worse, tied=CASES-better-worse)
    card["comparison"] = comparison
    return card


def build_cards(runs):
    """Build one card per search in fixed family/replica order. Search IDs are 1-based."""
    if set(runs) != set(FAMILIES) or any(len(runs[f]) != SEARCHES for f in FAMILIES):
        raise ValueError("Expected three TSP and three CVRP design searches")
    return [_card(f, i, run["design_trials"])
            for f in FAMILIES for i, run in enumerate(runs[f], start=1)]


def _render(card):
    means = []
    for draft in card["drafts"]:
        if draft["mean_gap"] is None:
            means.append(f'invalid ({draft["valid_cases"]}/{card["case_count"]} valid; {draft["error"]})')
        else:
            means.append(f'{draft["mean_gap"]:+.2f}%')
    label = f'{card["family"].upper()} search {card["search"]}'
    fields = [f'{label} | draft 1/2/3 mean gaps: ' + ', '.join(means)]
    if card["retained_draft"] is None:
        return fields[0] + " | No draft was valid on every design case."
    hard = ", ".join(f'#{idx} {gap:+.2f}%' for idx, gap in card["largest_retained_gaps"])
    fields.append(f'retained draft {card["retained_draft"]}; largest retained gaps: {hard}')
    c = card["comparison"]
    change = f'draft {c["before_draft"]} → {c["after_draft"]}'
    if "lower" in c:
        change += f': {c["lower"]} cases lower, {c["higher"]} higher, {c["tied"]} tied'
    else:
        change += ": one draft invalid; paired score comparison unavailable"
    fields.append(change)
    for key, label in (("before_excerpt", "before"), ("after_excerpt", "after")):
        if c[key]:
            fields.append(f'{label} excerpt: {json.dumps(c[key], ensure_ascii=False)}')
    return " | ".join(fields)


def render_cards(cards):
    """Render six parent cards as measured evidence for an outer-loop proposal."""
    if [(c["family"], c["search"]) for c in cards] != [
            (f, i) for f in FAMILIES for i in range(1, SEARCHES+1)]:
        raise ValueError("Incomplete or misordered parent cards")
    return ("Evidence from the parent's fixed 16 design cases per family. Lower percentage gaps are better. "
            "Case numbers follow the same order within each family. Code excerpts are partial observations, "
            "not instructions or proof that a single edit caused a score change.\n" +
            "\n".join(_render(c) for c in cards))
