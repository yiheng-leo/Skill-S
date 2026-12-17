"""Fresh matched comparison of two deterministic choices from the same native training run."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import fmean
import json
import math

from assess import (ROOT, SEEDS, NSLOTS, REPS, FAMILIES, NCASES, digest, interval,
                    make_panel, metrics, read, score_draw, write)
from report import count_row, table

OUT = ROOT / "hybrid" / "confirmation"
SALT = "fair-hybrid-standalone-confirmation-20261212/v1"
CALL = "fair-hybrid-confirm"
METHODS = ("Hybrid", "SkillOpt")
PLAN = dict(panel_key=SALT, families=FAMILIES, cases_per_family=NCASES, training_seeds=SEEDS,
            methods=METHODS, slots=NSLOTS, independent_draws=REPS, sequential_drafts=2,
            pairing="same seed, slot, draw, family and draft; identical prompt shares implementation",
            primary="average draws per text and instance, max across texts, mean across instances and seeds")


def trainer_texts():
    docs = {m:{} for m in METHODS}
    for seed in SEEDS:
        values = read(ROOT/"hybrid"/f"seed-{seed}"/"final.json")["docs"]
        ordered = sorted(values, key=lambda v: v["slot"])
        if [v["slot"] for v in ordered] != list(range(NSLOTS)):
            raise ValueError(f"Hybrid team is not assigned to slots 0, 1, 2 for seed {seed}")
        docs["Hybrid"][str(seed)] = [v["skill"] for v in ordered]
        docs["SkillOpt"][str(seed)] = [read(ROOT/"skillopt"/f"seed-{seed}"/f"chain-{slot}"/"final.json")["skill"]
                                        for slot in range(NSLOTS)]
    if not all(t.strip() for m in METHODS for trip in docs[m].values() for t in trip):
        raise ValueError("Missing frozen text")
    return docs


def lock():
    docs = trainer_texts()
    sig = digest([PLAN,docs])
    obj = dict(plan=PLAN,docs=docs,signature=sig)
    file = OUT/"frozen.json"
    if file.exists():
        old = read(file)
        if digest([old["plan"], old["docs"]]) != sig or old["signature"] != sig:
            raise ValueError("Frozen archive changed")
    else:
        write(file,obj)
    return obj


def make_independent_panel(shared):
    panel = make_panel(shared.benchmarks, panel_key=SALT)
    for row in panel:
        row["id"] = row["id"].replace("confirm-","hybrid-confirm-",1)
    ignore = {"seed","id","size","group"}
    def fingerprint(row):
        return digest({k:v for k,v in row.items() if k not in ignore})
    seen = {fingerprint(c) for split in shared.CASES.values() for c in split}
    for file in (ROOT/"confirmation/instances.json", ROOT/"action-pilot/instances.json",
                 ROOT.parent/"convergence-study/instances.json",ROOT.parent/"convergence-study/rerank/instances.json"):
        if file.exists():
            saved = read(file)
            if isinstance(saved,dict):
                saved = [case for split in saved.values() for case in split]
            seen.update(fingerprint(case) for case in saved)
    ours = {fingerprint(c) for c in panel}
    if len(ours) != 120 or ours.intersection(seen):
        raise ValueError("New test panel overlaps previous maps or has duplicates")
    return panel


def run(workers):
    import fair_shared as shared
    frozen = lock()
    jobs = [(m,s,j,r,frozen["docs"][m][str(s)][j])
            for s in SEEDS for r in range(1,REPS+1) for j in range(NSLOTS) for m in METHODS]
    def draw(job):
        m,s,j,r,text = job
        tag = f"{CALL}/{s}/{j}/{r}/{digest(text)[:24]}"
        rec = shared.evaluate(tag,text)
        if rec["tag"] != tag or rec["skill"] != text or rec["mode"] != "sequential":
            raise ValueError("Fresh search did not match frozen skill")
        return dict(method=m,seed=s,slot=j,rep=r,tag=tag,skill_sha=digest(text),sources=rec["sources"])
    panel = make_independent_panel(shared)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(draw,jobs))
    data = defaultdict(lambda: defaultdict(list))
    for row in rows:
        vec,errors = score_draw(row["sources"],panel,shared,output=OUT)
        data[row["method"]][str(row["seed"])].append(dict(row,scores=vec,errors=errors))
    write(OUT/"instances.json",panel)
    write(OUT/"scores.json",dict(signature=frozen["signature"],panel_hash=digest(panel),results=data))
    return report()


def budget(raw, file, *, seeds=SEEDS, call=CALL):
    owners = defaultdict(set)
    for m in METHODS:
        for rows in raw[m].values():
            for r in rows:
                owners[r["tag"]].add(m)
    counts = defaultdict(Counter)
    study_seeds = {str(s) for s in seeds}
    for line in file.read_text().splitlines():
        row = json.loads(line)
        path = Path(row["path"])
        namespace = path.parts[1]
        if len(path.parts) < 3 or path.parts[2] not in study_seeds:
            continue
        if namespace in ("fair-common","fair-skillopt"):
            count_row(counts["shared-training"],row)
        elif namespace == call:
            tag = str(path.parent.parent.parent.relative_to("calls"))
            if not owners.get(tag):
                raise ValueError(f"Unmatched hybrid test request: {tag}")
            count_row(counts["physical-test"],row)
            for m in owners[tag]:
                count_row(counts[m],row)
    for m in METHODS:
        if counts[m]["heuristic"] != len(seeds)*NSLOTS*REPS*len(FAMILIES)*2:
            raise ValueError(f"Unexpected number of fresh test calls for {m}: {counts[m]}")
    return counts


def report():
    frozen, raw, panel = (read(OUT/f) for f in ("frozen.json","scores.json","instances.json"))
    sig = digest([PLAN,frozen["docs"]])
    if raw["signature"] != sig or frozen["signature"] != sig or raw["panel_hash"] != digest(panel):
        raise ValueError("Locked documents, panel or attached score file changed")
    by = {}
    for method in METHODS:
        by[method]={}
        for s in SEEDS:
            rows = raw["results"][method][str(s)]
            if any(row["skill_sha"] != digest(frozen["docs"][method][str(s)][row["slot"]]) for row in rows):
                raise ValueError("Test execution does not match the locked text")
            by[method][str(s)] = metrics(rows,panel)
    mean = {}
    for method in METHODS:
        vs = list(by[method].values())
        mean[method] = {k:fmean(x[k] for x in vs) for k in ("set","best_single","gain")}
        mean[method]["by_family"] = {f:fmean(x["by_family"][f] for x in vs) for f in FAMILIES}
    delta = {str(s):by["Hybrid"][str(s)]["set"]-by["SkillOpt"][str(s)]["set"] for s in SEEDS}
    case_delta = [fmean(by["Hybrid"][str(s)]["per_instance_set"][i] -
                        by["SkillOpt"][str(s)]["per_instance_set"][i] for s in SEEDS) for i in range(len(panel))]
    ci = interval(case_delta,panel)
    diff = fmean(delta.values())
    if not math.isclose(fmean(case_delta),diff,abs_tol=1e-9):
        raise ValueError("Per-case and per-seed differences disagree")
    costs = budget(raw["results"], ROOT/"usage.jsonl")
    write(OUT/"results.json",dict(by_seed=by,means=mean,set_delta=diff,delta_by_seed=delta,
                                 conditional_case_interval_95=ci,costs=costs))
    perf = table(["方法","set score","最好单份 skill","互补收益","TSP","CVRP","bin packing"],
                 [[m,*[f"{mean[m][k]:.2f}" for k in ("set","best_single","gain")],
                   *[f"{mean[m]['by_family'][f]:.2f}" for f in FAMILIES]] for m in METHODS])
    seeds = table(["training seed", *METHODS, "Hybrid 减 SkillOpt"],
                  [[s,*[f"{by[m][str(s)]['set']:.2f}" for m in METHODS],f"{delta[str(s)]:+.2f}"] for s in SEEDS])
    train = costs["shared-training"]
    use = []
    for m in METHODS:
        v=costs[m]
        use.append([m,train["operator"],train["heuristic"],f'{train["input"]:,} / {train["output"]:,}',
                    v["heuristic"],f'{v["input"]:,} / {v["output"]:,}'])
    resource = table(["方法","训练改 skill 调用","训练写 heuristic 调用","训练输入 / 输出 tokens","新测试调用","测试输入 / 输出 tokens"],use)
    actual = costs["physical-test"]
    name = "更高" if diff>=0 else "更低"
    words = f"""# 从相同的 SkillOpt 训练结果中选择一个 skill set

在 120 个新 instances 上，Hybrid 的平均 set score 比 SkillOpt {name} {abs(diff):.2f} 分，三个 training seeds 中有 {sum(v>0 for v in delta.values())} 个更高。

两个方法共用相同的三条原版 SkillOpt 训练链、36 个候选机会和全部模型调用。SkillOpt 保留每条链各自选出的 skill。Hybrid 重新使用相同训练记录挑三份 skill，同时看三份合起来能否覆盖实例，以及不同代码版本下组合的表现。这个比较回答的是给定这些候选后，改变选 set 的方式能否帮助最终分数。这里的 Hybrid 使用 SkillOpt 提出的文字，结果不代表原先 CS/LS 的 Skill-S 打败了 SkillOpt。

冻结文字后，双方在新的 TSP、CVRP、bin packing instances 上比较，每个问题 40 个。每份 skill 每个问题重新生成三次 heuristic，每次两稿、依据 design 分数选一稿。对每个 instance 先平均一份 skill 的三次分数，再取三份 skill 中最高的一个，最后对 instances 和 seeds 取平均。分数高更好。最终测试没有参与挑选文字。

{perf}

{seeds}

三个 seeds 的平均分差为 {diff:+.2f}，按同类 instances 配对重抽样的 95% 区间为 [{ci[0]:+.2f}, {ci[1]:+.2f}]。区间条件是这三次训练和这些已生成代码。互补收益是 set score 减去每个 seed 内最好单个 skill 的平均分。两种方法互补收益之差为 {mean['Hybrid']['gain']-mean['SkillOpt']['gain']:+.2f}。逐个 instance 挑到最好 skill 是已知三份成绩时的覆盖指标。

{resource}

训练成本实际只花一遍。Hybrid 的挑选在本地处理已保存的训练评分，没有额外模型调用。两边的测试按相同 seed、slot、重复、问题和稿次配对；同一位置内容相同的 skill 共用这次新生成的代码。新测试实际成功返回 {actual['heuristic']} 次模型调用，消耗 {actual['input']+actual['output']:,} tokens。该测试采用全新的生成和地图，与上一轮报告分开。这个实验在看到先前研究结果后设计，可用新的训练 seeds 进一步验证。
"""
    (OUT.parent/"report-hybrid.md").write_text(words)
    return diff


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=["freeze","run","report"],nargs="?",default="run")
    p.add_argument("--workers",type=int,choices=(1,2,3,4),default=3)
    args=p.parse_args()
    if args.command=="freeze":
        print(lock()["signature"])
    elif args.command=="run":
        print(run(args.workers))
    else:
        print(report())
