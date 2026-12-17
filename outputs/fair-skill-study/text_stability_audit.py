"""Offline descriptive audit of stored implementations versus three fresh text-guided deployments."""
from collections import defaultdict
from statistics import fmean, median
import json
from pathlib import Path
import sys
import assess
import fair_shared as h

ROOT=assess.ROOT
OUT=ROOT/"text-stability"
SEEDS=assess.SEEDS
read=assess.read


def trained(panel_name,method,seed):
    if method=="SkillOpt":
        return [read(ROOT/"skillopt"/f"seed-{seed}"/f"chain-{i}"/"final.json") for i in range(3)]
    if method=="Skill-S":
        return read(ROOT/"skills"/f"seed-{seed}"/"final.json")["docs"]
    if method=="Hybrid":
        docs=read(ROOT/"hybrid"/f"seed-{seed}"/"final.json")["docs"]
        return [dict(read(ROOT/"records"/(d["tag"]+".json")),skill=d["skill"]) for d in sorted(docs,key=lambda d:d["slot"])]
    raise ValueError(method)


def set_value(rows):
    return fmean(max(x) for x in zip(*rows,strict=True))


def compute(name,path,method,seed):
    panel=read(path/"instances.json")
    frozen=read(path/"frozen.json")["docs"]
    rows=read(path/"scores.json")["results"][method][str(seed)]
    docs=trained(name,method,seed)
    assert [m["skill"] for m in docs]==frozen[method][str(seed)]
    training=[m["selection"] for m in docs]
    fixed=[]
    for m in docs:
        # Under the parent CPU lock; no model calls, saved candidate source only.
        vec,err=assess.score_draw(m["sources"],panel,h,output=path)
        fixed.append(vec)
    cold=assess.metrics(rows,panel)
    cells=[]; bydraw=[]; selections=[]; validsets=[]
    for j in range(3):
        sub=sorted((r for r in rows if r["slot"]==j),key=lambda r:r["rep"])
        assert len(sub)==3
        vals=[fmean(r['scores']) for r in sub]
        fail=[len(r["errors"]) for r in sub]
        fs=[r["scores"] for r in sub]
        selections.append([read(ROOT/"records"/(r["tag"]+".json"))["selection"] for r in sub])
        complete=[k for k in range(len(panel)) if all(v[k]>-100 for v in fs)]
        valid=[fmean(v[k] for k in complete) for v in fs] if complete else []
        if valid:validsets.append(max(valid)-min(valid))
        cells.append(dict(slot=j,range=max(vals)-min(vals),raw=vals,invalid_draws=fail,common_valid_n=len(complete),
                          common_valid_only_mean=valid,stored=fmean(fixed[j])))
        bydraw.append(fs)
    deployed_by_draw=[set_value([slot[k] for slot in bydraw]) for k in range(3)]
    selnew=[list(map(fmean,zip(*slots,strict=True))) for slots in selections]
    result=dict(learned_selection_code=set_value(training),old_code_new_panel=set_value(fixed),
                new_code_same_selection=set_value(selnew),new_code_new_panel=cold['set'],
                individual_ranges=cells,per_draw_sets=deployed_by_draw,valid_ranges=validsets)
    return result


def display(data):
    text=["# 同一份 skill，重新写代码后结果会变多少？","",
          "只分析已锁定的 skill；使用已保存的两个测试 panel、已生成的三次独立代码和训练时保留的代码。旧代码通过相同的隔离 evaluator 在相同测试 instances 上重新运行，没有新模型请求。每一行先在同一次训练的 3 份 skill 内按 instance 取最优，再对三个训练 seeds 取平均。","",
          "|测试组 / 方法|训练旧代码在 selection|训练旧代码在测试|新代码在同一 selection|新代码在同一测试|单份 skill 三次均分的极差中位数|三次失败数发生变化的份数|",
          "|---|---:|---:|---:|---:|---:|---:|"]
    for name,methods in data.items():
        for m,runs in methods.items():
            vals=list(runs.values()); cells=[c for d in vals for c in d["individual_ranges"]]
            rg=median(c["range"] for c in cells); bad=sum(len(set(c["invalid_draws"]))>1 for c in cells)
            summary=[fmean(d[k] for d in vals) for k in ("learned_selection_code","old_code_new_panel","new_code_same_selection","new_code_new_panel")]
            text.append("|"+name+" / "+m+"|"+"|".join(f"{v:.2f}" for v in summary)+f"|{rg:.2f}|{bad}/9|")
    text += ["","每次重新写代码都给同一份 skill 相同预算，每问题两稿，用 design 分数选一稿。新代码列先对同一 skill 在同一 instance 的三次得分取平均，再按 instance 取三份 skill 中的最高分。最后两列逐份 skill 计算，合计每种方法 9 份（3 slots × 3 seeds），极差等于三次测试平均分的最大值减最小值；同一份代码覆盖该问题下的多个 instances。","",
             "|测试组 / 对比|保留旧代码的分差|重新生成代码的分差|只用第 1 / 2 / 3 次生成时的分差|","|---|---:|---:|---|"]
    for name,methods in data.items():
        m=next(x for x in methods if x!="SkillOpt");a=methods[m];b=methods["SkillOpt"]
        diffs=[fmean(a[s][k]-b[s][k] for s in a) for k in ("old_code_new_panel","new_code_new_panel")]
        dd=[fmean(a[s]["per_draw_sets"][i]-b[s]["per_draw_sets"][i] for s in a) for i in range(3)]
        text.append(f"|{name} / {m} 减 SkillOpt|{diffs[0]:+.3f}|{diffs[1]:+.3f}|"+' / '.join(f'{v:+.2f}' for v in dd)+"|")
    text += ["","只保留一份 skill 的三次代码都成功运行的 instances，再算该 skill 三次均分的差距，可以排除部分运行错误的影响。各方法极差中位数如下；每份 skill 留下的 instances 可能不同，因此只作诊断。"]
    for label, methods in data.items():
        text.append("- "+label+"："+ "；".join(m+" "+f"{median([v for d in records.values() for v in d['valid_ranges']]):.2f}" for m,records in methods.items())+"。")
    text+=["","这些只是描述性比较。保留的旧代码经过训练选择，而新代码重新生成。差异包含当时选到好实现、随机生成波动以及不同文本带来的实际能力；三次生成无法把这几项完全分开。分次列允许每次生成在 instance 上各选最佳 skill，因此其平均值与正式三次平均后再选的指标可能不同。两个 panel 上的 SkillOpt 文字相同，不是六次独立训练。",
            "","可在未来的 training/selection 上预先测试：固定两种方法相同的总调用数，留出一部分用于为入围文字独立重写代码，并同时记录“能否运行”和“在双方均有效的实例上做得多好”。这样能检验训练时的 skill 排名能否预测它被新的 agent 使用时的排名。结果应在新的训练 seeds 和测试 panel 上重新确认。"]
    return '\n'.join(text)+'\n'


def main():
    data={}
    for name,path,methods in (("主实验",ROOT/"confirmation",("Skill-S","SkillOpt")),
                              ("同候选比较",ROOT/"hybrid/confirmation",("Hybrid","SkillOpt"))):
        data[name]={}
        for m in methods:
            data[name][m]={}
            for s in SEEDS:
                data[name][m][str(s)]=compute(name,path,m,s)
                print(name,m,s,flush=True)
    assess.write(OUT/"audit-data.json",data)
    (OUT/"audit-zh.md").write_text(display(data))
    print(OUT/"audit-zh.md",flush=True)


if __name__=="__main__":
    main()
