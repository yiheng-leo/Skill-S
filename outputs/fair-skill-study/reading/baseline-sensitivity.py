"""Read-only audit. Only the neutral training chains and their training prompts for seeds 301–303.

Run locally with: python3 -B reading/baseline-sensitivity.py
No project imports, model calls, test data, executable candidate code, or output files.
All calculations on the recorded proposals are conditional on the original histories.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import shutil
import statistics as st

ROOT = Path(__file__).resolve().parents[1]
SEEDS = (301, 302, 303)
FAMILIES = ("tsp", "cvrp", "bp")
EPS = 1e-9  # original points (only for classifying tiny numerical differences)
REPORT = defaultdict(Counter)
GATE, PAIRS, TIMELINE, DOCS = [], [], [], defaultdict(list)
DUPES = []


def guard():
    if shutil.disk_usage(ROOT).free < 40 * 1024**3:
        raise SystemExit("Stopping because free disk is below 40 GiB")
    now = datetime.now(timezone(timedelta(hours=8)))
    if now.date().isoformat() == "2026-12-13" and (now.hour, now.minute) >= (6, 30):
        raise SystemExit("Stop time reached for the original review day")


def read(f):
    rel = str(f.resolve().relative_to(ROOT))
    assert re.match(r"^(neutral-native/seed-30[123]|calls/fair-neutral-native/30[123])/chain-[012]/", rel)
    assert "test" not in rel and "readout" not in rel
    return f.read_text(encoding="utf-8")


def load(f):
    return json.loads(read(f))


def task_index(tid):
    _, fam, i = tid.split("-")
    return (int(i) - 1) * 3 + FAMILIES.index(fam)


def digest(s):
    return sha256(s.encode()).hexdigest()


def soft(x):
    return (x + 100) / 10000


def prompt(path):
    messages = load(path)["request"]["messages"]
    assert len(messages) == 2 and messages[-1]["role"] == "user"
    assert digest(json.dumps(messages, sort_keys=True)) == path.stem.split("-")[-1]
    return messages[-1]["content"]


def check_fast(directory, prev_meta):
    # Check the exact cached optimizer requests, not just generated local artifacts.
    n, q = 0, set()
    for f in directory.glob("analyst-*.json"):
        msg = prompt(f)
        ids = re.findall(r"^### Trajectory \d+ \(id=(design-[\w-]+)\)", msg, re.M)
        obs = re.findall(r"^\[step [12] obs\]\s+Draft score on this instance [+-]\d+\.\d{4}\.", msg, re.M)
        assert len(obs) == 2 * len(ids)
        n += len(ids)
        q.update(ids)
        if prev_meta:
            assert prev_meta in msg
        REPORT["fast_prompts"]["calls"] += 1
        REPORT["fast_prompts"]["with_meta"] += bool(prev_meta)
        REPORT["fast_prompts"]["raw_scores_seen"] += len(obs)
    assert n == len(q) == 40
    REPORT["fast_prompts"]["steps"] += 1


def check_gate(folder, prev, cand, row, text, seed, slot):
    stage = row["stage"]
    fast = stage.startswith("fast")
    rec = load(folder / ("step_record.json" if fast else "slow_result.json"))
    assert digest(text)[:16] == rec["candidate_hash"] and rec["action"] == row["action"]
    before = prev["selection"]
    after = cand["selection"]
    assert len(before) == len(after) == 36
    h0, h1 = [sum(x > 0 for x in v)/36 for v in (before, after)]
    s0, s1 = [st.mean(map(soft, v)) for v in (before, after)]
    assert math.isclose(s1, rec["selection_soft"], abs_tol=1e-13)
    assert math.isclose(h1, rec["selection_hard"], abs_tol=1e-13)
    delta = st.mean(after) - st.mean(before)
    won = row["action"].startswith("accept")
    assert won == (delta > EPS) and won == (s1 > s0 + EPS/10000)
    if fast:
        assert rec["gate_metric"] == "soft" and rec["candidate_gate_score"] == rec["selection_soft"]
    assert row["tag"] == (cand if won else prev)["tag"]
    kind = "fast" if fast else "slow"
    for section in ["gates", "gates_"+kind]:
        d = REPORT[section]
        d["tried"] += 1
        d["accepted"] += won
        d["tied_within_1e-9"] += abs(delta) <= EPS
        d["lower"] += delta < -EPS
        d["same36"] += before == after
        d["hard_only_would_accept"] += h1 > h0
        d["soft_only_accepts"] += won and h1 <= h0
        d["hard_only_accepts"] += not won and h1 > h0
        d["mixed05_would_accept"] += (h1+s1) > (h0+s0)+EPS/10000
        d["if_round_means_2dp"] += round(s1,2) > round(s0,2)
        d["ties_if_round_means_2dp"] += round(s1,2) == round(s0,2)
    GATE.append((seed,slot,stage,won,round(delta,4),round((h1-h0)*36)))
    return won


def check_default_seed(path, pairs):
    # Changing the displayed scores without disentangling cache tags and
    # generation seeds would also silently change the optimizer RNG seed.
    request = load(path)["request"]
    tag = path.with_suffix("").relative_to(ROOT / "calls").as_posix()
    assert request["seed"] == int(digest(json.dumps(tag))[:7],16)
    messages = request["messages"]
    before = messages[-1]["content"]
    labels = {pair["id"]: pair for pair in pairs}
    parts = re.split(r"^#### Task (design-[a-z]+-\d+): ",before,flags=re.M)
    assert len(parts) == 41
    for i in range(1,len(parts),2):
        tid = parts[i]
        parts[i] = "#### Task " + tid + ": "
        for side in ("prev","curr"):
            z = labels[tid][side]["soft"]
            status = "PASS" if labels[tid][side]["hard"] else "FAIL"
            prefix = f"- {side.title()} epoch: {status} (soft="
            token = f"{prefix}{z:.2f})"
            assert parts[i+1].count(token)==1
            parts[i+1] = parts[i+1].replace(token,f"{prefix}{z:.6f})")
    messages[-1]["content"]="".join(parts)
    sig = digest(json.dumps(messages,sort_keys=True))
    new_tag = tag.rsplit("-",1)[0] + "-" + sig
    changed = request["seed"] != int(digest(json.dumps(new_tag))[:7],16)
    REPORT["prompt_seed"]["would_shift"] += changed
    REPORT["prompt_seed"]["checked"] += 1


def get_comparison(directory, pairs):
    parts = []
    for role in ("slow_update","meta_skill"):
        req, = directory.glob(role+"-*.json")
        txt = prompt(req)
        check_default_seed(req, pairs)
        tail = txt.split("## Longitudinal Comparison Summary\n")
        assert len(tail) == 2
        parts.append(tail[-1])
        REPORT["pair_prompts"][role] += 1
    assert parts[0] == parts[1]
    matches = re.split(r"^#### Task (design-[a-z]+-\d+): ",parts[0],flags=re.M)
    chunks = dict(zip(matches[1::2],matches[2::2]))
    assert len(chunks)==20
    return chunks


def check_pairs(folder, directory, other, prev, seed, slot, epoch, won):
    q = load(folder / "comparison_pairs.json")
    assert len(q) == 20
    chunks = get_comparison(directory, q)
    same = prev["tag"] == other["tag"]
    k = Counter()
    for row in q:
        tid, cat = row["id"], row["category"]
        family = tid.split("-")[1]
        idx = task_index(tid)
        before, after = other["design"][idx], prev["design"][idx]
        piece = chunks[tid]
        for val, side, mark in [(before, "prev", "Prev"), (after, "curr", "Curr")]:
            assert row[side]["soft"] == soft(val) and row[side]["hard"] == int(val>0)
            status = "PASS" if val > 0 else "FAIL"
            assert f"- {mark} epoch: {status} (soft={soft(val):.2f}) — answer: N/A" in piece
            REPORT["2dp_values"][f"{soft(val):.2f}"] += 1
            REPORT["levels_"+family]["tie" if val==0 else "below" if val<0 else "above"]+=1
        shown = "**Previous epoch trajectory:**" in piece
        assert shown == ("**Current epoch trajectory:**" in piece) == (cat!="stable_success")
        if shown:
            for val in (before,after):
                assert f"Draft score on this instance {val:+.4f}." in piece
        if same:
            for side in ("prev","curr"):
                assert (folder / ("rollout_"+side) / "predictions" / tid / "conversation.json").exists()
            assert read(folder/"rollout_prev"/"predictions"/tid/"conversation.json") == read(folder/"rollout_curr"/"predictions"/tid/"conversation.json")
        change = abs(after-before)>EPS
        hidden = change and not shown and row["prev"]["hard"]==row["curr"]["hard"] and f"{soft(before):.2f}" == f"{soft(after):.2f}"
        for d in (REPORT["rows"],REPORT["rows_"+family],k):
            d["rows"] += 1
            d[cat] += 1
            d["changed"] += change
            d["up"] += after > before+EPS
            d["down"] += after < before-EPS
            d["hidden"] += hidden
            d["hidden_up"] += hidden and after > before
            d["hidden_down"] += hidden and after < before
            d["hidden_at_least_1pt"] += hidden and abs(after-before)>=1
            d["identical_record"] += same
            d["same_num_different_record"] += (not same) and not change
        if change:
            assert not same
            for precision in range(2,9):
                distinguishable = round(soft(before),precision) != round(soft(after),precision)
                REPORT["distinct_by_soft_dp"][precision] += distinguishable
            PAIRS.append((seed,slot,epoch,tid,before,after,hidden))
    d = REPORT["boundaries"]
    d["calls"] += 1
    d["same_record"] += same
    d["same_record_accepted"] += same and won
    d["different_record_accepted"] += not same and won
    d["any_changed"] += k["changed"]>0
    d["any_hidden"] += k["hidden"]>0
    d["any_hidden_accepted"] += won and k["hidden"]>0
    d["hidden_before_last"] += k["hidden"]>0 and epoch<4
    if k["hidden"] or won or not same:
        TIMELINE.append((seed,slot,epoch,same,k["changed"],k["hidden"],k["hidden_up"],k["hidden_down"],won))
    return bool(k["hidden"])


def audit(seed, slot):
    guard()
    base = ROOT/"neutral-native"/f"seed-{seed}"/f"chain-{slot}"
    cache = ROOT/"calls"/"fair-neutral-native"/str(seed)/f"chain-{slot}"/"optimizer"
    cfg = load(base/"native/config.json")
    expected = dict(gate_metric="soft", use_gate=True, slow_update_gate_with_selection=True,
                    use_meta_skill=True, use_slow_update=True, use_semantic_density=False,
                    longitudinal_pair_policy="mixed", slow_update_samples=20, num_epochs=4)
    for key,val in expected.items():
        assert cfg.get(key,False)==val
    history=load(base/"history.json")
    expected_stages = ["initial"]
    for epoch in range(1, 5):
        expected_stages += [f"fast-{2*epoch-1}", f"fast-{2*epoch}"]
        if epoch > 1:
            expected_stages.append(f"slow-{epoch}")
    assert [r["stage"] for r in history] == expected_stages
    by_tag={}
    for f in (base/"members").glob("*.json"):
        record=load(f)
        assert record["tag"] not in by_tag and digest(record["skill"])==f.stem
        assert record["mode"]=="sequential" and len(record["design"])==84
        by_tag[record["tag"]]=record
        DOCS[record["skill"]].append((seed,slot,record["tag"],st.mean(record["selection"])))
    starter=history[0]
    assert starter["stage"]=="initial"
    prev=by_tag[starter["tag"]]
    assert prev["skill"]==starter["skill"]==read(base/"initial.md")
    seen={prev["skill"]:("initial",prev["tag"])}
    prev_meta=""
    last_hidden=False
    others={}
    for i,row in enumerate(history[1:],1):
        stage=row["stage"]
        kind,idx=stage.split("-")
        num=int(idx)
        is_fast=kind=="fast"
        folder=base/"native"/(f"steps/step_{num:04d}" if is_fast else f"slow_update/epoch_{num:02d}")
        directory=cache/stage
        text=read(folder/"candidate_skill.md")
        cand=by_tag[row["proposed_tag"]]
        assert text==cand["skill"]
        if text in seen:
            first,tag=seen[text]
            assert tag==row["proposed_tag"]
            DUPES.append((seed,slot,first,stage,row["action"]))
        else:
            seen[text]=(stage,cand["tag"])
        won=check_gate(folder,prev,cand,row,text,seed,slot)
        if is_fast:
            check_fast(directory,prev_meta)
            epoch=(num+1)//2
            if num%2==0:
                others[epoch]=by_tag[row["tag"]]
            if last_hidden and prev_meta:
                REPORT["fast_prompts"]["steps_after_hidden_meta"]+=1
                REPORT["fast_prompts"]["accepted_after_hidden_meta"]+=won
        else:
            back=others[num-1]
            last_hidden=check_pairs(folder,directory,back,prev,seed,slot,num,won)
            data=load(base/f"native/meta_skill/epoch_{num:02d}/meta_skill_result.json")
            prev_meta=data.get("meta_skill_content","").strip()
            REPORT["meta"][data["action"]]+=1
            if not prev_meta:
                mpath, = directory.glob("meta_skill-*.json")
                response = load(mpath)["completion"]["choices"][0]
                assert response["finish_reason"]=="stop"
                content = response["message"]["content"]
                try:
                    json.loads(content)
                except json.JSONDecodeError:
                    check = json.loads(content+"}")
                    assert check.get("meta_skill_content")
                    REPORT["meta"]["would_parse_with_closing_brace"]+=1
                    REPORT["meta"]["no_content_before_last"]+=num<4
            if num<4:
                REPORT["meta"]["used_next_epoch"]+=bool(prev_meta)
                if last_hidden: REPORT["meta"]["hidden_used_next_epoch"]+=bool(prev_meta)
            others[num]=by_tag[row["tag"]]
        prev=by_tag[row["tag"]]
    assert len(seen)==len(by_tag)
    assert read(base/"native/best_skill.md")==prev["skill"]


def run():
    guard()
    for seed in SEEDS:
        for slot in range(3):
            audit(seed,slot)
    rep=[len(v) for v in DOCS.values() if len(v)>1]
    print(json.dumps(REPORT,indent=2,sort_keys=True))
    print("candidate evaluations / unique texts / repeated texts' multiplicities:",sum(map(len,DOCS.values())),len(DOCS),rep)
    print("within-chain repeated exact proposals (same record)",DUPES)
    print("across-chain repetition of exact text",[[tuple(c[:2])+(c[2].split("/")[-1],round(c[3],4)) for c in v] for v in DOCS.values() if len(v)>1])
    print("seed slot epoch same-record changed hidden hidden-up hidden-down accepted")
    for row in TIMELINE: print(*row)
    print("seed slot stage actual-accept delta_pts delta_positive_cases (if the soft vs hard decision differs)")
    for row in GATE:
        if row[3]!=(row[5]>0):print(*row)
    print("seed slot epoch id previous current change hidden")
    for seed,slot,epoch,tid,a,b,h in PAIRS:
        print(seed,slot,epoch,tid,f"{a:.4f}",f"{b:.4f}",f"{b-a:+.4f}",h)
    delta=[abs(b-a) for *_,a,b,h in PAIRS if h]
    print("hidden abs delta min/median/max",min(delta),st.median(delta),max(delta))
    print("hidden unique design case IDs",len({row[3] for row in PAIRS if row[-1]}))
    print("hidden boundaries distinct chains",len({row[:2] for row in PAIRS if row[-1]}))
    print("hidden rounds 2+3 vs round 4",sum(row[2]<4 and row[-1] for row in PAIRS),sum(row[2]==4 and row[-1] for row in PAIRS))


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Audit requires Python assertions enabled")
    run()

