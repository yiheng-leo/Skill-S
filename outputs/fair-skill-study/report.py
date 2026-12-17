"""Read finished artifacts, independently verify selection curves, and write the Chinese report."""
import argparse
from collections import Counter, defaultdict
import csv
from itertools import accumulate
import json
import math
import os
from pathlib import Path
from statistics import fmean, stdev
import tempfile

from assess import METHODS, SEEDS, ROOT, digest, summary

LABELS = {"tsp": "TSP", "cvrp": "CVRP", "bp": "bin packing"}


def same_maps_scores(root):
    path = root / "text-stability" / "audit-data.json"
    if not path.is_file():
        return {}
    audit = read(path)
    return {panel: {method: {
        key: fmean(seed[key] for seed in rows.values())
        for key in ("learned_selection_code", "new_code_same_selection",
                    "old_code_new_panel", "new_code_new_panel")}
        for method, rows in methods.items()} for panel, methods in audit.items()}


def read(path):
    return json.loads(path.read_text())


def set_score(vectors):
    if len(vectors) != 3 or any(len(v) != 36 for v in vectors):
        raise ValueError("Expected three vectors of 36 selection scores")
    return fmean(max(case) for case in zip(*vectors, strict=True))


def equivalent(a, b):
    return len(a) == len(b) and all(math.isclose(x, y, abs_tol=1e-7) for x, y in zip(a, b))


def from_native_chain(folder):
    """Recover selection rows from the native trainer's own initial and accepted evaluation files."""
    native = folder / "native"
    checkpoints = read(folder / "history.json")
    base = read(native / "selection_eval_baseline" / "adapter-results.json")
    ids = [r["id"] for r in base]
    assert len(ids) == len(set(ids)) == 36
    fast = read(native / "history.json")
    stages = [("initial", "initial", None)]
    for i, rec in enumerate(fast, 1):
        stages.append((f"fast-{i}", rec["action"], native / "steps" / f"step_{i:04d}"))
        if i >= 4 and i % 2 == 0:
            directory = native / "slow_update" / f"epoch_{i // 2:02d}"
            decision_file = directory / "slow_result.json"
            action = read(decision_file).get("action", "skip") if decision_file.exists() else "skip"
            stages.append((f"slow-{i // 2}", action, directory))
    result = []
    vals = [10000 * r["soft"] - 100 for r in base]
    for checkpoint, (label, action, directory) in zip(checkpoints, stages, strict=True):
        if (checkpoint["stage"], checkpoint["action"]) != (label, action):
            raise ValueError(f"Native checkpoint label or gate action differs at {folder} {label}")
        if action in ("accept", "accept_new_best", "force_accept"):
            rows = read(directory / "selection_eval" / "adapter-results.json")
            if [r["id"] for r in rows] != ids:
                raise ValueError(f"Instance order mismatch at {folder} {label}")
            vals = [10000 * r["soft"] - 100 for r in rows]
        if not equivalent(vals, checkpoint["selection"]):
            raise ValueError(f"Native retained scores differ at {folder} {label}")
        result.append(vals)
    return result


def curves(root):
    result = {}
    for seed in SEEDS:
        state = read(root / "skills" / f"seed-{seed}" / "state.json")
        members = {m["id"]: m for m in state["members"]}
        ss = [set_score([members[k]["selection"] for k in step["retained"]]) for step in state["rounds"]]
        if not equivalent(ss, [s["selection_mean"] for s in state["rounds"]]):
            raise ValueError("Skill-S saved curve differs from retained members")
        histories = [from_native_chain(root / "skillopt" / f"seed-{seed}" / f"chain-{i}") for i in range(3)]
        so = [set_score(v) for v in zip(*histories, strict=True)]
        if len(ss) != 12 or len(so) != 12 or not math.isclose(ss[0], so[0], abs_tol=1e-7):
            raise ValueError(f"Initialization or completed candidate budget differs in seed {seed}")
        result[("Skill-S", seed)], result[("SkillOpt", seed)] = ss, so
    return result


WIKI = "Skill-S（wiki）"
ACTION = "Skill-S（action feedback）"
SECONDARY = {m: m + "（24+12）" for m in METHODS}
PREFIX_NATIVE = {"initial", "fast-1", "fast-2", "fast-3", "fast-4", "slow-2", "fast-5", "fast-6"}
POST_NATIVE = {"slow-3", "fast-7", "fast-8", "slow-4"}


def count_row(counts, row):
    counts[row["kind"]] += 1
    counts["input"] += row["input_tokens"]
    counts["output"] += row["output_tokens"]


def budget(root, evidence, secondary=None, wiki=None, action=None):
    ownership = defaultdict(set)
    for mapped, bank in ((False,evidence), (True,secondary or {})):
        for method, seed_bank in bank.items():
            for items in seed_bank.values():
                for rec in items:
                    ownership[rec["tag"]].add(SECONDARY[method] if mapped else method)
    if wiki:
        for seed_bank in wiki["Skill-S"].values():
            for row in seed_bank:
                ownership[row["tag"]].add(WIKI)
    if action:
        for items in action["Skill-S"].values():
            for rec in items:
                ownership[rec["tag"]].add(ACTION)
    refill = defaultdict(set)
    if secondary:
        for family, display in (("skills", "Skill-S"), ("skillopt", "SkillOpt")):
            for seed in SEEDS:
                path = root / "stability" / family / f"seed-{seed}" / "six-evaluations.json"
                for doc in read(path):
                    for tag in doc["draw_tags"][1:]:
                        refill[tag].add(SECONDARY[display])
    ledgers = defaultdict(Counter)
    study_seeds = {str(s) for s in SEEDS}
    namespaces = {"fair-common","fair-skills","fair-skillopt","fair-confirm","fair-refit",
                  "fair-wiki","fair-action","fair-actionpilot-draw"}
    probe_path = root/"interface-probe"/"results.json"
    probe_tags = {r["tag"] for r in read(probe_path)} if probe_path.exists() else None
    native_cut = set()
    for line in (root / "usage.jsonl").read_text().splitlines():
        row = json.loads(line)
        rel = Path(row["path"])
        parts, arm = rel.parts, rel.parts[1]
        if arm == "interface-probe":
            tag = str(rel.relative_to("calls").with_suffix(""))
            if probe_tags is not None and tag not in probe_tags:
                continue
        elif arm not in namespaces or len(parts)<3 or parts[2] not in study_seeds:
            continue  # Other studies share the charging ledger and training prefixes.
        methods = set()
        count_row(ledgers["physical","all"], row)
        if arm == "interface-probe":
            count_row(ledgers["interface-probe","development"], row)
        elif arm == "fair-actionpilot-draw":
            count_row(ledgers["action-pilot","fresh_draws"], row)
        elif arm == "fair-action":
            if int(parts[3][1:]) <= 12:
                count_row(ledgers["action-pilot","training"],row)
                count_row(ledgers["action-pilot","incremental_prefix"],row)
            if action:
                methods.add(ACTION)
        elif arm == "fair-common":
            count_row(ledgers["action-pilot","training"],row)
            count_row(ledgers["plain-pilot","training"],row)
            if action:
                methods.add(ACTION)
            methods.update(METHODS)
            if wiki:
                methods.add(WIKI)
            if secondary:
                methods.update(SECONDARY.values())
            ledgers["shared", "training"]["calls"] += 1
        elif arm == "fair-wiki":
            if wiki:
                methods.add(WIKI)
                if parts[3] == "wiki":
                    if row["kind"] != "operator":
                        raise ValueError(f"Compiler call classified as heuristic: {rel}")
                    count_row(ledgers[WIKI, "compiler"], row)
        elif arm == "fair-skills":
            if int(parts[3][1:]) <= 12:
                count_row(ledgers["plain-pilot","training"],row)
            methods.add("Skill-S")
            if secondary and int(parts[3][1:]) <= 24:
                methods.add(SECONDARY["Skill-S"])
        elif arm == "fair-skillopt":
            methods.add("SkillOpt")
            if secondary:
                optimizer = parts[4] == "optimizer"
                stage = parts[5] if optimizer else parts[4]
                if stage not in PREFIX_NATIVE | POST_NATIVE:
                    raise ValueError(f"Unknown native stage on ledger: {rel}")
                # Native is serial within each chain. Check stages against call order.
                chain = tuple(parts[2:4])
                if stage in PREFIX_NATIVE:
                    if chain in native_cut:
                        raise ValueError(f"Ambiguous native training prefix for {chain}: {rel}")
                    if optimizer and parts[6].startswith(("meta_skill-", "slow_update-")) and stage != "slow-2":
                        raise ValueError(f"Longitudinal call with unexpected prefix stage: {rel}")
                    methods.add(SECONDARY["SkillOpt"])
                else:
                    native_cut.add(chain)
        elif arm in ("fair-confirm", "fair-refit"):
            tag = str(rel.parent.parent.parent.relative_to("calls"))
            methods.update((ownership if arm == "fair-confirm" else refill).get(tag, set()))
            if secondary and wiki and action and not methods:
                raise ValueError(f"Unattributed {arm} call: {rel}")
        else:
            raise ValueError(f"Unrecognized ledger partition: {arm}")
        phase = "confirmation" if arm == "fair-confirm" else "training"
        for m in methods:
            count_row(ledgers[m, phase], row)
            if arm == "fair-refit":
                count_row(ledgers[m,"refit"], row)
        if methods:
            count_row(ledgers["physical",phase], row)
    return ledgers


def make_figure(data, out):
    os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "fair-skill-study-mpl"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(10.1, 3.8), layout="constrained")
    x = list(range(3, 37, 3))
    colors = {"Skill-S": "#266451", "SkillOpt": "#965021"}
    for m in METHODS:
        for idx, ax in enumerate(axes):
            curves_by_seed = [list(accumulate(data[m, s], max)) if idx else data[m, s] for s in SEEDS]
            ys = list(zip(*curves_by_seed, strict=True))
            means, sd = [fmean(y) for y in ys], [stdev(y) for y in ys]
            ax.step(x, means, where="post", lw=1.8, color=colors[m], label=m)
            ax.plot(x, means, "o", color=colors[m], ms=2.8)
            ax.fill_between(x, [y-z for y,z in zip(means,sd)], [y+z for y,z in zip(means,sd)],
                            step="post", color=colors[m], alpha=0.10)
    for i, ax in enumerate(axes):
        ax.set(xticks=[3, 9, 15, 21, 27, 33, 36], xlim=(2.7, 36.3),
               xlabel="Cumulative skill proposal opportunities",
               title=["Current retained skill set", "Best selection score observed so far"][i])
        ax.grid(axis="y", color="#d9d9d9", lw=.6, alpha=.7)
        ax.spines[["right", "top"]].set_visible(False)
    axes[0].set_ylabel("Mean instance-best score on selection cases")
    axes[0].legend(frameon=False)
    for ext in ("png", "pdf"):
        fig.savefig(out/f"training-curves.{ext}", dpi=190, bbox_inches="tight")
    plt.close(fig)


def table(labels, rows):
    content = [labels, ["---"] * len(labels), *rows]
    return "\n".join("| " + " | ".join(map(str,row)) + " |" for row in content)


def fmt(x):
    return f"{x:.2f}"


def combined_section(root, original, primary, panel):
    audit = root / "stability" / "confirmation"
    raw, lock, p2 = [read(audit/name) for name in ("scores.json","frozen.json","instances.json")]
    if (p2 != panel or raw["panel_sha"] != digest(panel) or raw["signature"] != lock["signature"]):
        raise ValueError("Secondary confirmation has mismatched skill freeze or test cases.")
    for name, directory in (("Skill-S","skills"), ("SkillOpt","skillopt")):
        for seed in SEEDS:
            final = read(root/"stability"/directory/f"seed-{seed}"/"final.json")
            if final["prefix_slots"] != 24 or final["refit_evaluations"] != 12:
                raise ValueError(f"Unexpected secondary budget for {name} seed {seed}")
            if lock["docs"][name][str(seed)] != [r["skill"] for r in final["docs"]]:
                raise ValueError("Second-arm freeze disagrees with training outputs")
    secondary = summary(raw["results"], panel)
    if secondary != read(audit/"results.json"):
        raise ValueError("Raw secondary scores disagree with published means")
    cross = summary({"Skill-S": raw["results"]["Skill-S"], "SkillOpt": original["SkillOpt"]}, panel)
    descriptions = ["Skill-S − SkillOpt", "Skill-S（24+12）− SkillOpt", "Skill-S（24+12）− SkillOpt（24+12）"]
    contrasts = []
    for title, stats in zip(descriptions, (primary, cross, secondary)):
        delta = stats["paired_set_delta_Skill_S_minus_SkillOpt"]
        ci = stats["conditional_paired_case_interval_95"]
        contrasts.append([title, f"{delta:+.2f}", *[f"{stats['paired_per_seed'][str(s)]:+.2f}" for s in SEEDS],
                          f"[{fmt(ci[0])}, {fmt(ci[1])}]"])
    diff = table(["左边减右边", "平均差", *[f"seed {s}" for s in SEEDS], "给定这三次训练的 instance 区间"], contrasts)
    names = [*METHODS, *SECONDARY.values()]
    perf = []
    for name in names:
        m = name.split("（")[0]
        stats = (secondary if name in SECONDARY.values() else primary)["methods"][m]
        perf.append([name,*[fmt(stats[k]) for k in ("set","best_single","gain")],
                     *[fmt(stats["by_family"][f]) for f in LABELS]])
    scores = table(["方法", "set score ↑", "最好单个 skill", "互补收益", *LABELS.values()], perf)
    ledger = budget(root, original, raw["results"])
    resources = []
    for m in names:
        t, fresh = ledger[m,"training"], ledger[m,"confirmation"]
        resources.append([m,t["operator"],t["heuristic"],ledger[m,"refit"]["heuristic"],
                          f'{t["input"]:,} / {t["output"]:,}',fresh["heuristic"],
                          f'{fresh["input"]:,} / {fresh["output"]:,}',
                          f'{t["input"]+t["output"]+fresh["input"]+fresh["output"]:,}'])
    costs = table(["方法","训练：改 skill 调用","训练：写 heuristic 调用","其中重复评估的调用",
                   "训练输入 / 输出 tokens","测试调用","测试输入 / 输出 tokens","合计 tokens"], resources)
    phys = ledger["physical","training"] + ledger["physical","confirmation"]
    return f"""## 追加比较：把一部分搜索预算花在重复评估上

另两组在看到本次测试分数前就确定了。每个 seed 先用 24 个位置产生候选，挑出 6 份文字；每份再独立评估 2 次，用去另外 12 个位置。把一份 skill 原始评估和两次新评估的 selection 分数取平均，再从 6 份中选出 3 份组成最终 set。SkillOpt 的前 24 个位置从三条链分别取开头 8 个阶段，直到第六次 fast 更新（包含第二个 epoch 末的 slow）。这组额外比较也允许先前被 gate 拒绝的候选进入 shortlist。上面的主实验保留原版 SkillOpt 输出的三份 skill。

{scores}

{diff}

正数表示这一行左边的方法分数更高，负数表示右边更高。第一行是预先确定的主比较。后两行在同一批 instances 上分别回答“重复评估后的 Skill-S 能否超过完整原版训练输出”和“双方都用重复评估时谁更高”。这些区间只反映同类 instances 的抽样波动，条件是本次训练和代码生成结果。若优势只出现在追加比较，需用新的训练 seeds 和测试 instances 再验证一次。

### 四组实验的模型预算

{costs}

每一行给出单独运行该方法应计的完整预算；重复评估已包含在训练调用内。共用的训练前缀、完全相同的重复评估和测试生成，分别计入用到它们的方法。四行相加会重复计算。这四组（合并重复项）实际返回 {phys["operator"]+phys["heuristic"]:,} 次模型调用，总计 {phys["input"]+phys["output"]:,} tokens（输入 {phys["input"]:,}，输出 {phys["output"]:,}）。
"""


def wiki_section(root, original, primary, panel):
    audit = root / "wiki" / "confirmation"
    raw, lock, p2 = [read(audit/n) for n in ("scores.json","frozen.json","instances.json")]
    if p2 != panel or raw["panel_sha"] != digest(panel) or raw["signature"] != lock["signature"]:
        raise ValueError("Wiki evaluation panel or frozen text mismatch")
    wiki = raw["results"]
    checkpoint = []
    replay_diffs = 0
    for seed in SEEDS:
        folder = root/"wiki"/f"seed-{seed}"
        docs = read(folder/"final.json")["docs"]
        if lock["docs"]["Skill-S"][str(seed)] != [d["skill"] for d in docs]:
            raise ValueError("Wiki skill freeze disagrees with the trainer")
        checkpoint.extend(read(folder/"wiki"/f"round-{i:02d}.json") for i in range(1,12))
        pri = original["SkillOpt"][str(seed)]
        against = wiki["SkillOpt"][str(seed)]
        key = lambda r:(r["slot"], r["rep"])
        for p,q in zip(sorted(pri,key=key), sorted(against,key=key), strict=True):
            if any(p[f] != q[f] for f in ("slot","rep","tag","skill_sha","sources")):
                raise ValueError("Wiki comparator used different SkillOpt documents or generated programs")
            replay_diffs += sum(not math.isclose(x,y,abs_tol=1e-8) for x,y in zip(p["scores"],q["scores"],strict=True))
    if summary(wiki,panel) != read(audit/"results.json"):
        raise ValueError("Wiki summary disagrees with raw data")
    native = summary({"Skill-S":wiki["Skill-S"], "SkillOpt":original["SkillOpt"]}, panel)
    plain = summary({"Skill-S":wiki["Skill-S"], "SkillOpt":original["Skill-S"]}, panel)
    rows = []
    for method, stats in ((WIKI, native["methods"]["Skill-S"]), *primary["methods"].items()):
        rows.append([method,*[fmt(stats[k]) for k in ("set","best_single","gain")],
                     *[fmt(stats["by_family"][f]) for f in LABELS]])
    perf = table(["方法","set score","最好单个 skill","互补收益",*LABELS.values()], rows)
    rows = []
    for label, d in (("wiki 减普通 Skill-S",plain), ("wiki 减完整 SkillOpt",native)):
        lo,hi = d["conditional_paired_case_interval_95"]
        improvement = d["methods"]["Skill-S"]["gain"] - d["methods"]["SkillOpt"]["gain"]
        rows.append([label,f"{d['paired_set_delta_Skill_S_minus_SkillOpt']:+.2f}",
                     *[f"{d['paired_per_seed'][str(seed)]:+.2f}" for seed in SEEDS],
                     f"[{fmt(lo)}, {fmt(hi)}]", f"{improvement:+.2f}"])
    contrasts = table(["比较","set score 分差",*[f"seed {s}" for s in SEEDS],"分差的条件 95% 区间","互补收益之差"],rows)
    led = budget(root,original,wiki=wiki)
    comp = led[WIKI,"compiler"]
    if comp["operator"] != sum(c["called"] for c in checkpoint):
        raise ValueError("Wiki compiler ledger count differs from training checkpoints")
    rows = []
    for m in (WIKI, "Skill-S", "SkillOpt"):
        train, test = led[m,"training"], led[m,"confirmation"]
        rows.append([m,train["operator"]-led[m,"compiler"]["operator"],led[m,"compiler"]["operator"],
                     train["heuristic"],f'{train["input"]:,} / {train["output"]:,}',
                     test["heuristic"],f'{test["input"]:,} / {test["output"]:,}'])
    costs = table(["方法","其他修改／分析 skill 调用","整理 wiki 调用","训练写 heuristic 调用",
                   "训练输入 / 输出 tokens","测试调用","测试输入 / 输出 tokens"], rows)
    secondary_path = root / "stability" / "confirmation" / "scores.json"
    secondary = read(secondary_path)["results"] if secondary_path.exists() else None
    all_costs = budget(root,original,secondary,wiki)
    physical = all_costs["physical","training"] + all_costs["physical","confirmation"]
    cost_scope = "全部五种设置" if secondary else "本节这三种设置"
    return f"""
## 额外实验：训练 Skill-S 时加入 wiki

普通 Skill-S 的 proposer 根据当前保留的 skill 及其表现提出下一轮候选。wiki 版在同样的 36 个候选位置、相同初始 skill 和相同选择规则下，每轮还看到本次训练先前留下的笔记，包括被淘汰候选的经验。笔记由另一次模型调用整理，最多保留八条，附训练记录编号。笔记只给提出新 skill 的 agent。最终写 heuristic 的 agent 只拿到当前 skill 和双方共用的任务说明。

{perf}

{contrasts}

正分差表示 wiki 版得分更高。区间基于相同测试 instances 的配对抽样，条件是本次训练 seeds 和已生成代码。互补收益之差讲的是“按 instance 选 skill”比“固定用各自最好的一个 skill”多得多少分。训练方式的主比较仍然在报告开头。这一组同时改变了可见历史和整理历史的计算量，观察到的变化属于整个 wiki 设置。

{costs}

wiki 整理单独花了 {comp["operator"]} 次模型调用，输入 {comp["input"]:,} tokens、输出 {comp["output"]:,} tokens。{sum(c["called"] and c["compiler_fallback"] for c in checkpoint)} 次调用没有生成可用的带引用笔记，程序改存训练组均值。额外的笔记也会使 proposer 的输入变长，已计入总训练 tokens。完整 SkillOpt 的代码和普通实验逐份核对相同，该比较统一取主实验的 SkillOpt 测试分；再次回放这些代码时有 {replay_diffs} 个分数与原记录不同。{cost_scope}实际成功返回的模型请求合计 {physical["operator"]+physical["heuristic"]:,} 次，共 {physical["input"]+physical["output"]:,} tokens，每次共享调用只计一次。
"""


def action_pilot_section(root, ledger):
    r = read(root / "action-pilot" / "results.json")
    scores = r["methods"]
    ds = {str(s): scores["action"][str(s)] - scores["ordinary"][str(s)] for s in SEEDS}
    delta = fmean(ds.values())
    wins = sum(v > 0 for v in ds.values())
    promote = delta >= .5 and wins >= 2
    if (not math.isclose(delta,r["delta"],abs_tol=1e-8) or promote != r["promote"] or
            not equivalent([ds[str(s)] for s in SEEDS],[r["by_seed"][str(s)] for s in SEEDS])):
        raise ValueError("Pilot difference or promotion decision disagrees with recorded scores")
    rows = [[s, fmt(scores["ordinary"][str(s)]), fmt(scores["action"][str(s)]), f"{ds[str(s)]:+.2f}"] for s in SEEDS]
    rows.append(["三次平均",fmt(fmean(scores["ordinary"].values())),fmt(fmean(scores["action"].values())),f"{delta:+.2f}"])
    scores_table = table(["training seed","普通 Skill-S","action feedback","action 减普通"],rows)
    decision = "通过门槛，进入完整训练" if promote else "未通过门槛，停在开发试验"
    prefix, fresh = ledger["action-pilot","incremental_prefix"], ledger["action-pilot","fresh_draws"]
    shared = ledger["shared","training"]["calls"]
    return f"""
## 开发试验：把改变一个动作的后果告诉 proposer

在旧的 bin packing design instances 上，把选中 heuristic 的一次动作换进去，然后继续用同一个 reference heuristic。266 次不同选择中，只有 3 次少用了 bin，18 次多用了 bin，245 次最终一样多。多个选择来自同一批 instances。这个观察促使我们尝试在提出新 skill 时加入这些已测的动作后果，让 agent 分清哪些改变对结果有影响。

双方各跑到第 12 个候选位置，锁定三份 skill，然后在同一批 36 个新开发 instances 上打分。每份 skill 在每个问题上独立做两次两版 heuristic 搜索，先平均两次，再逐个 instance 选最高分。门槛提前定为平均至少提高 0.5 分，而且至少两个 seeds 获胜。实测平均分差 {delta:+.2f}，{wins}/3 个 seeds 获胜，**{decision}**。

{scores_table}

普通 Skill-S 直接复用主实验的训练前缀，两边共用的初始化合计 {shared} 次调用。action 新训练的 4–12 号候选额外产生 {prefix["operator"]+prefix["heuristic"]} 次调用（{prefix["input"]+prefix["output"]:,} tokens）；两个方法在开发集上重新写代码合计另用 {fresh["heuristic"]} 次调用（{fresh["input"]+fresh["output"]:,} tokens），共用的代码只计一次。动作对照通过本地程序回放生成，没有另外调用模型整理笔记。若进入完整训练，4–12 号候选继续沿用，只在总账计一次。
"""


def action_test_section(root, original, primary, panel):
    audit = root/"action"/"confirmation"
    raw, locked, p2 = [read(audit/n) for n in ("scores.json","frozen.json","instances.json")]
    action = raw["results"]
    if p2 != panel or raw["panel_sha"] != digest(panel) or raw["signature"] != locked["signature"]:
        raise ValueError("Action confirmation panel or freeze mismatch")
    replay = 0
    for seed in SEEDS:
        s = str(seed)
        docs = read(root/"action"/f"seed-{s}"/"final.json")["docs"]
        if locked["docs"]["Skill-S"][s] != [d["skill"] for d in docs]:
            raise ValueError("Action skill freeze disagrees with training")
        key = lambda r:(r["slot"],r["rep"])
        for p,q in zip(sorted(original["SkillOpt"][s],key=key),sorted(action["SkillOpt"][s],key=key),strict=True):
            if any(p[f]!=q[f] for f in ("slot","rep","tag","skill_sha","sources")):
                raise ValueError("Different native code in action confirmation")
            replay += sum(not math.isclose(x,y,abs_tol=1e-8) for x,y in zip(p["scores"],q["scores"],strict=True))
    if summary(action,panel) != read(audit/"results.json"):
        raise ValueError("Action confirmation summary differs from underlying draws")
    against = {m:summary({"Skill-S":action["Skill-S"],"SkillOpt":original[m]},panel) for m in METHODS}
    stats = against["SkillOpt"]["methods"]["Skill-S"]
    scores = table(["方法","set score","最好单个 skill","互补收益",*LABELS.values()],
                   [[name,*[fmt(v[k]) for k in ("set","best_single","gain")],
                     *[fmt(v["by_family"][f]) for f in LABELS]]
                    for name,v in ((ACTION,stats),*primary["methods"].items())])
    rows = []
    for m,val in against.items():
        ci=val["conditional_paired_case_interval_95"]
        rows.append([f"action 减 {m}",f"{val['paired_set_delta_Skill_S_minus_SkillOpt']:+.2f}",
                     *[f"{val['paired_per_seed'][str(s)]:+.2f}" for s in SEEDS],f"[{fmt(ci[0])}, {fmt(ci[1])}]",
                     f"{stats['gain']-primary['methods'][m]['gain']:+.2f}"])
    deltas = table(["比较","set score 分差",*[f"seed {s}" for s in SEEDS],"条件 95% 区间","互补收益之差"],rows)
    ledger = budget(root,original,action=action)
    t,test=ledger[ACTION,"training"],ledger[ACTION,"confirmation"]
    hi = "包括前 12 个候选位置"
    return f"""
## action feedback 的独立测试

通过开发门槛后继续训练至和主实验相同的 36 个候选位置。训练只把旧 design instances 上已测的动作后果提供给修改 skill 的 agent。测试时，写 heuristic 的 agent 只看到当前 skill 和共用的任务说明。

{scores}

{deltas}

正分差表示 action 版的分数更高。区间只反映在这三个已训练 set 和已生成代码下抽取同类 instances 的不确定性。单步替换后用 reference 继续完成任务，代表这个后续策略下的局部后果。对于需要连续改变几个动作的策略，这个信号可能不同。完整 SkillOpt 复用主实验的对照代码与得分；独立回放代码时有 {replay} 个分数与原记录不同。

单独运行 action 的 36 个位置（{hi}）需 {t["operator"]} 次提出 skill、{t["heuristic"]} 次写 heuristic，训练输入 / 输出为 {t["input"]:,} / {t["output"]:,} tokens。最后在相同的 120 个 instances 上比较，重新生成 heuristic 另用 {test["heuristic"]} 次调用（输入 / 输出 {test["input"]:,} / {test["output"]:,} tokens）。先前用于判断是否继续的 36 个开发 instances 的额外生成开销单列在上一节。
"""


def make_report(root, out):
    audit = root / "confirmation"
    raw, lock, panel = [read(audit / name) for name in ("scores.json", "frozen.json", "instances.json")]
    if raw["signature"] != lock["signature"] or raw["panel_sha"] != digest(panel):
        raise ValueError("Confirmation inputs do not match original freeze")
    results = summary(raw["results"], panel)
    if results != read(audit / "results.json"):
        raise ValueError("Reported confirmation does not match rescored raw draws")
    by, averages = results["per_training_seed"], results["methods"]
    delta = results["paired_set_delta_Skill_S_minus_SkillOpt"]
    interval = results["conditional_paired_case_interval_95"]
    data = curves(root)
    out.mkdir(parents=True, exist_ok=True)
    ledger = budget(root, raw["results"])
    make_figure(data, out)
    with (out / "training-curve-data.csv").open("w", newline="") as handle:
        w = csv.writer(handle)
        w.writerow(["method", "seed", "opportunities", "current_selection", "best_selection_so_far"])
        for (m,s), vals in data.items():
            for i,(v,b) in enumerate(zip(vals, accumulate(vals,max)),1):
                w.writerow([m,s,3*i,v,b])
    sign = "高" if delta > 0 else "低"
    verdict = f"在 120 个新 instances 上，按三个 training seeds 取平均，Skill-S 的 set score 比 SkillOpt {sign} {abs(delta):.2f} 分。" if abs(delta) >= .005 else "在 120 个新 instances 上，两个方法的平均 set score 保留两位小数后相同。"
    wins = sum(x>0 for x in results["paired_per_seed"].values())
    perf = table(["方法", "set score ↑", "最好单个 skill ↑", "互补收益", *LABELS.values()],
                 [[m, *[fmt(averages[m][k]) for k in ("set","best_single","gain")],
                   *[fmt(averages[m]["by_family"][f]) for f in LABELS]] for m in METHODS])
    seeds = table(["training seed", *METHODS, "Skill-S 减 SkillOpt"],
                  [[s,*[fmt(by[m][str(s)]["set"]) for m in METHODS],fmt(results["paired_per_seed"][str(s)])] for s in SEEDS])
    rows = []
    for phase in ("training", "confirmation"):
        for m in METHODS:
            c = ledger[m,phase]
            rows.append(["训练" if phase == "training" else "重新生成 heuristic",
                         m,c["heuristic"],c["operator"],f'{c["input"]:,}',f'{c["output"]:,}'])
    costs = table(["阶段","方法","写 heuristic 的调用","写／修改／分析 skill 的调用","输入 tokens","输出 tokens"], rows)
    text = f"""# Skill-S 与 SkillOpt 的独立测试

{verdict} 三次独立训练中，Skill-S 有 {wins} 次得分更高。

## 相同条件下比较什么

我们比较两种方法训练出的 **skill 文字**。每种方法使用相同模型、相同的 3 份初始 skill、相同的数据，每个 seed 各有 **36 次提出 skill 的机会**。这个数包含 3 份初始 skill。两种方法都让每份新 skill 指导 agent 为 TSP、CVRP 和 bin packing 分别写两版 Python heuristic。第二版可以看到第一版代码和分数。每个问题有 28 个 design instances，用它们选一版代码，再把留下的代码放到每个问题各 12 个 selection instances 上打分。

SkillOpt 的 3 份 skill 分别训练。每份走原版 trainer 的 4 个 epochs，包括 8 次 fast 更新和 3 次 slow 更新机会。更新通过 selection 检查才接受。启用了 slow/meta，并给 trainer 两版代码和各自的 design 实例分数。评估任务和模型使用我们的共同设置。这是原版训练方法在新任务上的适配。[SkillOpt 原版代码](https://github.com/microsoft/SkillOpt/tree/1729976294d07511131d391063da5fce22353d60)

Skill-S 每轮从当前 set 出发，提出 3 份候选 skill，共 11 轮。LS 修改已有 skill，CS 针对当前 set 做得差的 instances 提出另一个做法。保留 set 时，给整组覆盖的分数 75% 权重，给其中最好单个 skill 的分数 25% 权重，同时参考 design 和 selection。

## 最终测试结果

训练完成后先锁定双方的 skill 文字，再用 **120 个新 instances** 做一次最终比较。每个问题 40 个，每份 skill 在每个问题上从头做三次独立的两版 heuristic 搜索。以一个 TSP instance 为例，分别算出 A、B、C 各自三次的平均分，取三个平均分中最高的那个。这样每个 instance 得到一个分。120 个分的平均就是一个 seed 的 **set score**。分数为 0 表示和 reference heuristic 一样好，越高越好。该指标允许在知道每份 skill 的成绩后选择，实际使用中的 skill 检索是另一个问题。

{perf}

“最好单个 skill”表示如果全部 120 个 instances 都用同一份 skill，三份里哪一份的平均分最高。“互补收益”是 set score 减去这个分数。上表先按每个 seed 分别计算，再取平均。互补收益大说明逐个 instance 选 skill 比固定只用一份多得了一些分；强弱比较看预先确定的 set score。

{seeds}

在各类 instance 内重新抽样，Skill-S 减 SkillOpt 的 95% 区间为 [{fmt(interval[0])}, {fmt(interval[1])}] 分。这个范围仅反映这三个已训练 set 和已生成代码在不同 instance 上的波动。不同 training seeds 之间的波动请看上表。

## 训练曲线

![Training curves](training-curves.png)

横轴从 3 到 36，每次多 3 表示双方又各用完一轮的 3 个候选机会。左图显示当时保留的 3 份 skill 在 36 个 selection instances 上的 set score。右图保留截至该轮表现最好的一次，所以只会上升或持平。线为三个 seeds 的平均，阴影为这三个值的一个样本标准差。训练曲线使用当时保留的代码，最终测试重新生成代码。

## 两种方法实际用了多少模型调用

{costs}

三份初始 skill 在三个 seeds 总共使用 {ledger['shared','training']['calls']} 次写 heuristic 的调用。这部分实际只运行一遍，表中给两种方法的训练预算分别计入一次。每种方法最终测试的目标预算相同，等于 3 个 seeds × 3 份 skill × 3 个问题 × 3 次重复 × 2 版代码。若两边共享完全相同的一次生成，表中也给双方分别计入。表中 tokens 为模型返回的使用量，按成功返回的请求统计。

"""
    if (root / 'stability' / 'confirmation' / 'results.json').is_file():
        text += combined_section(root, raw['results'], results, panel)
    if (root / "wiki" / "confirmation" / "results.json").is_file():
        text += wiki_section(root, raw["results"], results, panel)
    if (root / "action-pilot" / "results.json").is_file():
        text += action_pilot_section(root,ledger)
    if (root / "action" / "confirmation" / "results.json").is_file():
        text += action_test_section(root,raw["results"],results,panel)
    diag = ledger["interface-probe","development"]
    if diag:
        actual = ledger["physical","all"]
        text += f"""
## 单列的开发诊断开销

interface probe 检查 agent 写 bin packing 代码时，一个明确的输出格式提醒能否减少错误。只使用 design instances。这项诊断单独花了 {diag["heuristic"]+diag["operator"]:,} 次调用、输入 {diag["input"]:,} tokens、输出 {diag["output"]:,} tokens。上面各方法的训练和测试预算均排除了这笔开销。把所有已记录的训练、测试和开发诊断成功请求各计一次，整个实验总共 {actual["heuristic"]+actual["operator"]:,} 次调用、{actual["input"]+actual["output"]:,} tokens。
"""
    probe_file = root / "interface-probe" / "results.json"
    if probe_file.is_file():
        probes = read(probe_file)
        rows = []
        for m in METHODS:
            for reminder in (False, True):
                used = [row for row in probes if row["method"] == m and row["reminder"] == reminder]
                rows.append([m, "有" if reminder else "无", f"{sum(row['valid'] for row in used)}/{len(used)}", fmt(fmean(row["mean"] for row in used))])
        text += "\n" + table(["开发诊断方法","bin packing 输出提醒","能在全部 design instances 运行","平均分"],rows)
        text += "\n\n这组 skill 按是否有历史格式错误特意选取，比例只描述这个诊断样本。\n"
    replay = same_maps_scores(root)
    if replay:
        old = "learned_selection_code"
        new = "new_code_same_selection"
        a = replay["主实验"]["Skill-S"]
        b = replay["主实验"]["SkillOpt"]
        h = replay["同候选比较"]["Hybrid"]
        n = replay["同候选比较"]["SkillOpt"]
        text += f"""

## 同样的 36 道题，换一份代码会怎样？

题目和 skill 文字都固定。先让训练时选中的 heuristic 再跑这 36 道题，再把原来的 skill 交给新 agent 重新写 heuristic，按正式测试方式打分。普通 Skill-S 的 set 从 **{a[old]:.2f} 变为 {a[new]:.2f}**；完整 SkillOpt 从 **{b[old]:.2f} 变为 {b[new]:.2f}**。所以交付一份 skill 时，训练里那份好代码的成绩不一定能重现。

另一次同候选比较也有这个现象。Hybrid 相比完整 SkillOpt，用训练代码在这 36 道题上高 {h[old]-n[old]:.2f} 分；文字相同、代码重写后，领先只剩 {h[new]-n[new]:.2f} 分。这个检查可以区分换地图和换代码的影响。它无法单独判断 agent 是否遵守了每条 skill 指令。[逐项结果与复现方法](../text-stability/audit-zh.md)
"""
    (out / "report-zh.md").write_text(text)
    return verdict


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "report")
    parser.add_argument("--pilot-only", action="store_true", help="read and report the development decision before confirmation")
    opts=parser.parse_args()
    if opts.pilot_only:
        print(action_pilot_section(ROOT,budget(ROOT,{})))
    else:
        print(make_report(ROOT, opts.output))
