"""Assess conditional native training against the frozen native comparator on the follow-up panel."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from dataclasses import dataclass

from assess import (ROOT, SEEDS, NSLOTS, REPS, FAMILIES, digest, read, write,
                    score_draw, summary)
from hybrid_confirm import SALT, CALL as BASE_CALL
from report import count_row, table

DIR = ROOT / "team-native"
OUT = DIR / "confirmation"
BASE = ROOT / "hybrid" / "confirmation"
CALL = "fair-team-confirm"
PLAN = dict(panel=SALT, baseline="full native SkillOpt", seeds=SEEDS,
            inner_drafts=2, independent_draws=REPS, slots=NSLOTS,
            pairing="same seed, original slot, draw, family, draft as baseline, exact matching text reuses scored baseline row",
            primary="mean fresh draws per text and instance then best text per instance",
            conditional_training="anchor chain reused; teammates fixed for remaining sequentially trained native chains")


@dataclass(frozen=True)
class TeamStudy:
    seeds: tuple
    training: Path
    out: Path
    baseline: Path
    baseline_call: str
    call: str
    salt: str
    plan: dict

ORIGINAL = TeamStudy(SEEDS,DIR,OUT,BASE,BASE_CALL,CALL,SALT,PLAN)


def lock(study=ORIGINAL):
    base = read(study.baseline/"frozen.json")
    if base["plan"].get("panel_key",base["plan"].get("panel_salt")) != study.salt or digest([base["plan"],base["docs"]]) != base["signature"]:
        raise ValueError("Native comparator is not the locked follow-up control")
    docs,orders = {},{}
    for seed in study.seeds:
        rec = read(study.training/f"seed-{seed}"/"final.json")
        rows = sorted(rec["docs"],key=lambda r:r["slot"])
        if (rec["opportunities"]!=36 or sorted(rec["order"])!=list(range(NSLOTS)) or
                [r["slot"] for r in rows]!=list(range(NSLOTS)) or any(not r["skill"].strip() for r in rows)):
            raise ValueError("Expected completed three-chain team run with original slots")
        s = str(seed)
        docs[s] = [r["skill"] for r in rows]
        orders[s] = rec["order"]
        j = orders[s][0]
        if docs[s][j] != base["docs"]["SkillOpt"][s][j]:
            raise ValueError(f"Inconsistent reused anchor in seed {seed}")
    body = dict(plan=study.plan,docs=docs,orders=orders,baseline_signature=base["signature"])
    sig = digest(body)
    file = study.out/"frozen.json"
    if file.exists():
        existing = read(file)
        if existing.pop("signature")!=sig or digest(existing)!=sig:
            raise ValueError("Conditional team or protocol changed after freeze")
    else:
        write(file,dict(**body,signature=sig))
    return dict(**body,signature=sig)


def native_data(frozen,study=ORIGINAL):
    raw = read(study.baseline/"scores.json")
    panel = read(study.baseline/"instances.json")
    if not (study.baseline/"results.json").exists():
        raise ValueError("Complete hybrid follow-up baseline assessment required before scoring")
    if raw["signature"]!=frozen["baseline_signature"] or raw["panel_hash"]!=digest(panel):
        raise ValueError("Native scores changed relative to the frozen follow-up comparator")
    old = read(study.baseline/"frozen.json")["docs"]["SkillOpt"]
    baseline = raw["results"]["SkillOpt"]
    indices = {}
    for seed in study.seeds:
        s = str(seed)
        rows = {(r["slot"],r["rep"]):r for r in baseline[s]}
        if len(rows)!=NSLOTS*REPS:
            raise ValueError("Missing comparator draws")
        for slot in range(NSLOTS):
            sid=digest(old[s][slot])
            for rep in range(1,REPS+1):
                r=rows[slot,rep]
                if r["tag"]!=f"{study.baseline_call}/{s}/{slot}/{rep}/{sid[:24]}" or r["skill_sha"]!=sid:
                    raise ValueError("Unpaired baseline row")
                indices[seed,slot,rep]=r
    return panel,baseline,indices


def run(workers,study=ORIGINAL):
    import fair_shared as shared
    frozen=lock(study)
    panel,baseline,indices=native_data(frozen,study)
    jobs=[(s,slot,rep) for s in study.seeds for rep in range(1,REPS+1) for slot in range(NSLOTS)]
    def draw(job):
        s,slot,rep=job
        old=indices[s,slot,rep]
        skill=frozen["docs"][str(s)][slot]
        sid=digest(skill)
        if sid==old["skill_sha"]:
            return dict(old,method="Team-native",reused_native=True)
        tag=f"{study.call}/{s}/{slot}/{rep}/{sid[:24]}"
        code=shared.evaluate(tag,skill)
        if code["skill"]!=skill or code["tag"]!=tag or code["mode"]!="sequential":
            raise ValueError("Changed paired draft chain")
        return dict(method="Team-native",seed=s,slot=slot,rep=rep,tag=tag,skill_sha=sid,
                    sources=code["sources"],reused_native=False)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        trials=list(pool.map(draw,jobs))
    scores=defaultdict(list)
    for r in trials:
        if not r["reused_native"]:
            r["scores"],r["errors"]=score_draw(r["sources"],panel,shared,output=study.out)
        scores[str(r["seed"])].append(r)
    write(study.out/"scores.json",dict(signature=frozen["signature"],baseline_signature=frozen["baseline_signature"],
                                 panel_hash=digest(panel),results={"Team-native":scores,"SkillOpt":baseline}))
    return report(study)


def costs(orders,teams,base,file,study=ORIGINAL):
    owner=defaultdict(set)
    for label,bank in (("Team-native",teams),("SkillOpt",base)):
        for rows in bank.values():
            for r in rows:
                owner[r["tag"]].add(label)
    billed=defaultdict(Counter)
    study_seeds={str(s) for s in study.seeds}
    for line in file.read_text().splitlines():
        row=json.loads(line); path=Path(row["path"]);parts=path.parts; arm=parts[1]
        if len(parts)<3 or parts[2] not in study_seeds:
            continue
        if arm in ("fair-common","fair-skillopt","fair-teamopt"):
            native=arm in ("fair-common","fair-skillopt")
            if native:count_row(billed["SkillOpt-training"],row)
            if (arm in ("fair-common","fair-teamopt") or
                    (arm=="fair-skillopt" and int(parts[3].split("-")[-1])==orders[parts[2]][0])):
                count_row(billed["Team-native-training"],row)
            if arm=="fair-teamopt":
                if int(parts[3].split("-")[-1])==orders[parts[2]][0]:
                    raise ValueError("Reused native anchor was recharged as conditional training")
                count_row(billed["incremental-training"],row)
        elif arm in (study.baseline_call,study.call):
            tag=str(path.parent.parent.parent.relative_to("calls"))
            if arm==study.call and not owner.get(tag):
                raise ValueError("Unattributed team confirmation")
            for label in owner[tag]:
                count_row(billed[f"{label}-test"],row)
            if arm==study.call:count_row(billed["incremental-test"],row)
    for m in ("Team-native","SkillOpt"):
        if billed[f"{m}-test"]["heuristic"]!=len(study.seeds)*NSLOTS*REPS*len(FAMILIES)*2:
            raise ValueError("Deployment call budget does not match locked protocol")
    return billed


def report(study=ORIGINAL):
    frozen=read(study.out/"frozen.json");raw=read(study.out/"scores.json")
    if frozen["signature"]!=digest({k:v for k,v in frozen.items() if k!="signature"}):
        raise ValueError("Frozen signature invalid")
    panel,base,idx=native_data(frozen,study)
    if raw["panel_hash"]!=digest(panel) or raw["signature"]!=frozen["signature"] or raw["results"]["SkillOpt"]!=base:
        raise ValueError("Native comparison panel, docs or raw scores differ")
    teams=raw["results"]["Team-native"]
    matches={}; orders=frozen["orders"]
    for s in study.seeds:
        seed=str(s);matches[seed]=[]
        for slot in range(NSLOTS):
            skill=frozen["docs"][seed][slot]; sid=digest(skill)
            same=idx[s,slot,1]["skill_sha"]==sid
            matches[seed].append(same)
            for r in [t for t in teams[seed] if t["slot"]==slot]:
                prefix=study.baseline_call if same else study.call; rep=r["rep"]
                if r["tag"]!=f"{prefix}/{s}/{slot}/{rep}/{sid[:24]}" or r["skill_sha"]!=sid or r["reused_native"]!=same:
                    raise ValueError("Unexpected cache source or text")
                if same and (r["sources"]!=idx[s,slot,rep]["sources"] or r["scores"]!=idx[s,slot,rep]["scores"]):
                    raise ValueError("Reused baseline text has different code or scores")
    summary_data=summary({"Skill-S":teams,"SkillOpt":base},panel,seeds=study.seeds)
    mean={"Team-native":summary_data["methods"]["Skill-S"],"SkillOpt":summary_data["methods"]["SkillOpt"]}
    by={"Team-native":summary_data["per_training_seed"]["Skill-S"],"SkillOpt":summary_data["per_training_seed"]["SkillOpt"]}
    delta=summary_data["paired_set_delta_Skill_S_minus_SkillOpt"]
    deltas=summary_data["paired_per_seed"]; ci=summary_data["conditional_paired_case_interval_95"]
    ledger=costs(orders,teams,base,ROOT/"usage.jsonl",study)
    write(study.out/"results.json",dict(means=mean,by_seed=by,set_delta=delta,delta_by_seed=deltas,
                                 conditional_case_interval_95=ci,native_anchor_by_seed={s:o[0] for s,o in orders.items()},
                                 native_doc_unchanged_by_seed=matches,costs=ledger))
    scores=table(["方法","set score","最好单个 skill","互补收益","TSP","CVRP","bin packing"],
                 [[m,*[f"{v[k]:.2f}" for k in ("set","best_single","gain")],*[f"{v['by_family'][f]:.2f}" for f in FAMILIES]]
                  for m,v in mean.items()])
    rows=[]
    for s in study.seeds:
        k=str(s); changed=[str(i+1) for i,unchanged in enumerate(matches[k]) if not unchanged]
        rows.append([s,orders[k][0]+1,"、".join(changed) or "无",*[f"{by[m][k]['set']:.2f}" for m in mean],f"{deltas[k]:+.2f}"])
    seedtable=table(["seed","复用 anchor 的槽位","文字有改变的槽位",*list(mean),"分差"],rows)
    resources=[]
    for m in mean:
        train=ledger[m+"-training"]; test=ledger[m+"-test"]
        resources.append([m,train["operator"],train["heuristic"],f'{train["input"]:,} / {train["output"]:,}',
                          test["heuristic"],f'{test["input"]:,} / {test["output"]:,}'])
    charges=table(["方法","训练改 skill 调用","训练写 heuristic 调用","训练输入 / 输出 tokens",
                   "测试调用","测试输入 / 输出 tokens"],resources)
    changed=sum(not b for row in matches.values() for b in row)
    it=ledger["incremental-training"]; ev=ledger["incremental-test"]
    verdict=(f"实测平均高 {delta:.2f} 分。" if delta>0 else
             f"实测平均低 {-delta:.2f} 分，这次没有超过完整 SkillOpt。" if delta<0 else
             "两种方法同分，这次没有取得更高分数。")
    text=f"""# 按队友表现训练后续 skill，有没有帮助？

{verdict} 三个 training seeds 中有 {sum(v>0 for v in deltas.values())} 个 seed 的 set score 更高。三个 seeds 共九个槽位，后续训练最终改变了 {changed} 份文字。

每个 seed 保留一份原版 SkillOpt 训练出的 anchor。之后两条链仍使用 SkillOpt 的原版更新过程，但让 proposer 看到既有队友在哪些实例上表现更好；每个实例的训练分数给“候选和队友的最高分”75% 权重、候选自己的分数 25% 权重。这项比较同时改变了反馈和更新检查。两种方法都有 36 个候选机会。完整的 SkillOpt 对照使用独立训练的三份 skill。

{scores}

{seedtable}

测试和同一轮 Hybrid 比较共用 120 个新 instances 与完整 SkillOpt 对照，分数越高越好。每一份 skill、每一问题独立做三次两版 heuristic 搜索。逐个 instance 先算每份 skill 三次的平均，再取三份中的最高分。互补收益是 set score 减去当次训练最好单个 skill 的平均分。Team-native 的互补收益相对原版变化 {mean['Team-native']['gain']-mean['SkillOpt']['gain']:+.2f} 分。给定三次训练且使用已生成代码，按各类 instances 配对重抽样，平均 set score 分差的 95% 区间为 [{ci[0]:+.2f}, {ci[1]:+.2f}]。同一批地图也用于 Hybrid 比较，因此这两项对照共享 instances 和部分代码。

{charges}

表中是单独运行两种方法各自应计的完整预算。Team-native 包括共用初始化、每个 seed 的完整 anchor 链和两条新训练链。新增训练实际用了 {it['operator']+it['heuristic']:,} 次调用、{it['input']+it['output']:,} tokens。测试中与完整 SkillOpt 同槽位而且文字完全相同的文档复用该位置的代码和分数；另有 {ev['heuristic']} 次新增测试调用、{ev['input']+ev['output']:,} tokens，与 Hybrid 选 set 的训练及测试开销分别记录。
"""
    (study.out.parent/"report-team.md").write_text(text)
    return delta


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command",choices=["freeze","run","report"],nargs="?",default="run")
    cli.add_argument("--workers",type=int,choices=(1,2,3,4),default=3)
    args=cli.parse_args()
    if args.command=="freeze":print(lock()["signature"])
    elif args.command=="run":print(run(args.workers))
    else:print(report())
