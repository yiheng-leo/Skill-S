"""Render completed paired studies and save the physical-call ledger snapshot."""
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph
from pypdf import PdfReader

from assess import ROOT, SEEDS, digest, read
from report import ACTION, SECONDARY, budget, count_row, same_maps_scores

OUT = ROOT / "report" / "skill-s-fair-comparison.pdf"
FONT = "BriefCN"
FONT_PATH = Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf")
W,H=A4
LEFT=42
RIGHT=W-LEFT
WIDTH=RIGHT-LEFT
INK=HexColor("#172E36")
SOFT=HexColor("#49636A")
ACCENT=HexColor("#176557")
MUTED=HexColor("#E8F1EE")
RULE=HexColor("#CAD6D4")
LIGHT=HexColor("#F4F7F7")
WHITE=HexColor("#FFFFFF")


def physical_snapshot(path):
    raw=path.read_bytes()
    total=Counter(); namespaces=defaultdict(Counter); paths=set(); times=[]
    for line in raw.splitlines():
        item=json.loads(line)
        call=Path(item["path"])
        if (len(call.parts)<3 or call.parts[0]!="calls" or call in paths
                or item["kind"] not in {"heuristic","operator"}):
            raise ValueError(f"Missing or duplicated request identity {call}")
        paths.add(call)
        times.append(item["at"])
        count_row(total,item)
        count_row(namespaces[call.parts[1]],item)
    def pack(row):
        return dict(calls=row["operator"]+row["heuristic"],operators=row["operator"],
                    heuristics=row["heuristic"],input_tokens=row["input"],output_tokens=row["output"],
                    total_tokens=row["input"]+row["output"])
    return dict(scope="All successful model requests in the fair-skill-study ledger; shared requests counted once.",
                ledger_sha256=hashlib.sha256(raw).hexdigest(),through=max(times),total=pack(total),
                by_namespace={group:pack(row) for group,row in sorted(namespaces.items())})


def example_results():
    from example_followup import pilot_report
    directory=ROOT/"example-skill"
    if not (directory/"results.json").is_file():
        return None
    status=pilot_report()
    pilot=read(directory/"results.json")
    panel=read(directory/"instances.json")
    plan=read(directory/"protocol.json")
    if plan["training_seeds"]!=list(SEEDS) or len(panel)!=36 or digest(panel)!=plan["panel_hash"]:
        raise ValueError("Wrong worked-example pilot seeds or development panel")
    budgets=read(directory/"budget.json")["by_category"]
    extra=ROOT/"example-replication"
    rep=None
    if (extra/"results.json").is_file():
        if status["status"]!="pass":
            raise ValueError("A replication exists despite a failed worked-example pilot")
        rep=read(extra/"results.json")
        baseline=read(ROOT/"replication"/"confirmation"/"results.json")["means"]["SkillOpt"]
        samepanel=read(ROOT/"replication"/"confirmation"/"scores.json")["panel_hash"]
        samecases=read(extra/"scores.json")["panel_hash"]==samepanel
        if (not samecases or set(rep["paired_per_seed"])!={"201","202","203"}
                or abs(rep["methods"]["SkillOpt"]["set"]-baseline["set"])>1e-9):
            raise ValueError("Worked-example new-seed replication does not match fixed native control")
        rep["budget"]=read(extra/"budget.json")["by_category"]
    return dict(pilot=pilot,budget=budgets,gate=status["status"],replica=rep)


def format_comparison(replica):
    path=ROOT/"format-control"/"confirmation"/"results.json"
    if not path.is_file():
        return None
    from format_curves import extract, METHODS as chart_methods
    data=read(path)
    panel_hash=read(ROOT/"replication"/"confirmation"/"scores.json")["panel_hash"]
    if (replica is None or data["panel_hash"]!=panel_hash
            or abs(replica["means"]["SkillOpt"]["set"]-data["means"]["native"]["set"])>1e-8):
        raise ValueError("Matched-format study panel or control differs from replication")
    for name in ("original","open","native"):
        if set(data["by_seed"][name])!={"201","202","203"}:
            raise ValueError("Missing matched-format seeds")
    selected=data["contrasts"]["open_minus_original"]
    if abs(data["means"]["open"]["set"]-data["means"]["original"]["set"]-selected["set_delta"])>1e-8:
        raise ValueError("Matched-format score difference disagrees with its means")
    curves={}
    for name,folder,protocol in (("original","skills","design-both-anchor-v1"),
                                 ("open","format-study","open-format-csls-v1")):
        scores=extract(ROOT,folder,(201,202,203),protocol)
        curves[name]=[[fmean(col) for col in zip(*(scores[chart_methods[0],seed][idx] for seed in (201,202,203)),strict=True)]
                      for idx in (0,1)]
    data["curves"]=curves
    return data


def gap_results():
    folder=ROOT/"recoverable"
    if not (folder/"pilot"/"results.json").is_file():
        return None
    result={"diagnosis":read(folder/"design-diagnosis.json")["summary"],"confirmation":None}
    panels=set()
    for path in (ROOT/"confirmation"/"instances.json",ROOT/"hybrid"/"confirmation"/"instances.json",
                 ROOT/"replication"/"confirmation"/"instances.json",ROOT/"example-skill"/"instances.json"):
        if path.is_file():panels.add(digest(read(path)))
    for stage,seeds,n,slots,reps in (("pilot",(101,102,103),36,12,2),("confirmation",(201,202,203),120,36,3)):
        audit=folder/stage
        if not (audit/"results.json").is_file():continue
        scores=read(audit/"results.json")
        plan=read(audit/"protocol.json");panel=read(audit/"instances.json")
        if (plan["panel_sha"]!=scores["panel_hash"] or digest(panel)!=scores["panel_hash"]
                or len(panel)!=n or scores["panel_hash"] in panels or plan["opportunities"]!=slots
                or plan["independent_draws"]!=reps or list(seeds)!=plan["seeds"]
                or set(scores["by_seed"]["gap"])!={str(s) for s in seeds}):
            raise ValueError(f"Wrong panel, budget or training seeds in recoverable {stage}")
        panels.add(scores["panel_hash"])
        result[stage]=scores
    d=result["pilot"]["contrasts"]["gap_minus_original"]
    gate=d["set_delta"]>=0.5 and sum(x>0 for x in d["delta_by_seed"].values())>=2
    if gate!=result["pilot"]["advance"] or (result["confirmation"] and not gate):
        raise ValueError("Recoverable branch gate disagrees with reported results")
    return result


def load_study():
    primary=read(ROOT/"confirmation/results.json")
    stability=read(ROOT/"stability/confirmation/results.json")
    action=read(ROOT/"action/confirmation/results.json")
    led=budget(ROOT,read(ROOT/"confirmation/scores.json")["results"],
               read(ROOT/"stability/confirmation/scores.json")["results"],
               action=read(ROOT/"action/confirmation/scores.json")["results"])
    methods=[("SkillOpt",primary["methods"]["SkillOpt"],"SkillOpt"),
             ("Skill-S",primary["methods"]["Skill-S"],"Skill-S"),
             ("SkillOpt (24+12)",stability["methods"]["SkillOpt"],SECONDARY["SkillOpt"]),
             ("Skill-S (24+12)",stability["methods"]["Skill-S"],SECONDARY["Skill-S"]),
             ("Skill-S (action)",action["methods"]["Skill-S"],ACTION)]
    rows=[[n, v["set"],v["best_single"],v["gain"],v["by_family"]["tsp"],v["by_family"]["cvrp"],v["by_family"]["bp"],
           (led[k,"training"]["input"]+led[k,"training"]["output"])/1e6] for n,v,k in methods]
    hybrid=read(ROOT/"hybrid/confirmation/results.json")
    team=read(ROOT/"team-native/confirmation/results.json")
    distinct=read(ROOT/"hybrid/confirmation/scores.json")["panel_hash"]
    if distinct!=read(ROOT/"team-native/confirmation/scores.json")["panel_hash"]:
        raise ValueError("The follow-up comparisons do not share one panel")
    if hybrid["means"]["SkillOpt"]!=team["means"]["SkillOpt"]:
        raise ValueError("The follow-up comparisons do not share the same measured baseline")
    if distinct==read(ROOT/"confirmation/scores.json")["panel_sha"]:
        raise ValueError("Two test panels must be distinct")
    fscores={m:(h["means"][m],h["set_delta"],h["delta_by_seed"],h["conditional_case_interval_95"])
             for m,h in (("Hybrid",hybrid),("Team-native",team))}
    h=hybrid["costs"];t=team["costs"]
    budgets=[("SkillOpt",h["shared-training"],h["SkillOpt"]),
             ("Hybrid",h["shared-training"],h["Hybrid"]),
             ("Team-native",t["Team-native-training"],t["Team-native-test"])]
    rep_dir = ROOT/"replication"/"confirmation"
    replica = None
    if (rep_dir/"results.json").is_file():
        replica = read(rep_dir/"results.json")
        expected = ("201", "202", "203")
        if sorted(replica["delta_by_seed"]) != list(expected):
            raise ValueError("Unexpected replication training seeds")
        rep_hash = read(rep_dir/"scores.json")["panel_hash"]
        if (rep_hash in {distinct,read(ROOT/"confirmation/scores.json")["panel_sha"]} or
                rep_hash != read(ROOT/"replication"/"protocol.json")["panel_digest"]):
            raise ValueError("Independent replication panel mismatch")
        frozen=read(rep_dir/"frozen.json")["docs"]
        replica["swaps"] = [sum(a!=b for a,b in zip(frozen["Hybrid"][k],frozen["SkillOpt"][k],strict=True))
                            for k in expected]
        replica["arms"] = replication_arms(replica, rep_hash)
        decision = ROOT/"team-replication"/"decision.json"
        replica["team_gate"] = read(decision)["status"] if decision.exists() else None
    return dict(replica=replica,rows=rows,replay=same_maps_scores(ROOT),format_control=format_comparison(replica),gap=gap_results(),
                example=example_results(),ledger_snapshot=physical_snapshot(ROOT/"usage.jsonl"),
                primary_delta=primary["paired_set_delta_Skill_S_minus_SkillOpt"],
                primary_ci=primary["conditional_paired_case_interval_95"],
                primary_seeds=primary["paired_per_seed"], secondary_delta=stability["paired_set_delta_Skill_S_minus_SkillOpt"],
                action_delta=action["paired_set_delta_Skill_S_minus_SkillOpt"],
                unchanged=team["native_doc_unchanged_by_seed"],results=fscores,
                baseline=hybrid["means"]["SkillOpt"],budgets=budgets,
                actionpilot=read(ROOT/"action-pilot/results.json"),hybrid_new=h["physical-test"]["heuristic"],
                team_new=t["incremental-test"].get("heuristic",0),physical=led["physical","all"])


def replication_arms(replica, panel_hash):
    arms = {"SkillOpt": (replica["means"]["SkillOpt"], {}, None, replica["costs"]["shared-training"],
                        replica["costs"]["SkillOpt"]),
            "Hybrid": (replica["means"]["Hybrid"], replica["delta_by_seed"],
                       replica["conditional_case_interval_95"], replica["costs"]["shared-training"],
                       replica["costs"]["Hybrid"])}
    for key, folder, scores in (("开放格式 Skill-S","format-study","draws.json"),
                                ("Team-native","team-replication","scores.json")):
        directory=ROOT/folder/"confirmation"
        if not (directory/"results.json").is_file():
            continue
        if read(directory/scores)["panel_hash"] != panel_hash:
            raise ValueError(f"{folder} used a different replication panel")
        data=read(directory/"results.json")
        if folder=="format-study":
            native=data["methods"]["SkillOpt"]
            arm=(data["methods"]["Skill-S"],data["paired_per_seed"],data["conditional_paired_case_interval_95"],
                 data["costs"]["format-training"],data["costs"]["format-test"])
        else:
            native=data["means"]["SkillOpt"]
            arm=(data["means"]["Team-native"],data["delta_by_seed"],data["conditional_case_interval_95"],
                 data["costs"]["Team-native-training"],data["costs"]["Team-native-test"])
        if abs(native["set"]-arms["SkillOpt"][0]["set"])>1e-8 or set(arm[1])!={"201","202","203"}:
            raise ValueError(f"{folder} used a different measured control or training seeds")
        arms[key]=arm
    return arms


class Sheet:
    def __init__(self,c,pages):
        self.c=c
        self.pages=pages

    def label(self,x,y,s,size=10,color=INK,align="left",font=FONT):
        c=self.c;c.setFont(font,size);c.setFillColor(color)
        getattr(c,{"left":"drawString","right":"drawRightString","center":"drawCentredString"}[align])(x,H-y,str(s))

    def line(self,y,x=LEFT,to=RIGHT,col=RULE):
        c=self.c;c.setStrokeColor(col);c.setLineWidth(.65);c.line(x,H-y,to,H-y)

    def rect(self,x,y,w,h,color):
        self.c.setFillColor(color);self.c.rect(x,H-y-h,w,h,stroke=0,fill=1)

    def para(self,y,text,*,size=10.6,width=WIDTH,left=LEFT,color=INK,leading=17):
        style=ParagraphStyle("body",fontName=FONT,fontSize=size,leading=leading,textColor=color,
                             alignment=TA_LEFT,wordWrap="CJK",splitLongWords=0)
        p=Paragraph(escape(text),style)
        _,h=p.wrap(width,H)
        p.drawOn(self.c,left,H-y-h);return y+h

    def start(self,num,title,kicker):
        self.label(LEFT,41,"Skill-S   /   实验结果",10,ACCENT)
        self.label(RIGHT,41,"2026.12",9,SOFT,"right")
        self.line(53)
        self.label(LEFT,94,title,25)
        self.label(LEFT,117,kicker,10.3,SOFT)
        self.line(787)
        self.label(LEFT,807,"Skill-S 与 SkillOpt    ·    配对实验",9,SOFT)
        self.label(RIGHT,807,f"{num} / {self.pages}",9,SOFT,"right")

    def heading(self,y,title):
        self.label(LEFT,y,title,13,ACCENT);return y+10

    def focus(self,y,text):
        height=54
        self.rect(LEFT,y,WIDTH,height,MUTED)
        self.rect(LEFT,y,3,height,ACCENT)
        bottom=self.para(y+8,text,left=LEFT+12,width=WIDTH-22,size=11.6,leading=18.2)
        if bottom>y+height-3:raise ValueError("Takeaway text overflow")
        return y+height

    def table(self,y,heads,rows,widths,*,highlight=(),fs=10,step=27):
        if abs(sum(widths)-WIDTH)>0.1:raise ValueError("Table widths")
        self.rect(LEFT,y,WIDTH,27,INK)
        for i,row in enumerate([heads,*rows]):
            top=y+i*step if i==0 else y+27+(i-1)*step
            rh=27 if i==0 else step
            if i:
                if i-1 in highlight:self.rect(LEFT,top,WIDTH,rh,MUTED)
                elif i%2==0:self.rect(LEFT,top,WIDTH,rh,LIGHT)
                self.line(top+rh)
            x=LEFT
            for j,(v,w) in enumerate(zip(row,widths,strict=True)):
                text=str(v);size=9.15 if i==0 else fs
                c=WHITE if i==0 else INK
                if pdfmetrics.stringWidth(text,FONT,size)>w-9:
                    raise ValueError(f"Table cell overflow: {text}, {w}")
                self.label(x+5 if j==0 else x+w-5,top+rh*.65,text,size,c,"left" if j==0 else "right")
                x+=w
        return y+27+len(rows)*step


def word_delta(v):
    if v>0:return f"高 {v:.2f} 分"
    if v<0:return f"低 {abs(v):.2f} 分"
    return "同分"


def page_names(study):
    return ["summary","primary","followup"]+[k for k in ("replica","example","format_control","gap") if study.get(k)]


def page_count(study):
    return len(page_names(study))


def page_number(study,name):
    return page_names(study).index(name)+1


def draw(study,destination):
    if FONT not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(FONT,str(FONT_PATH)))
    c=canvas.Canvas(str(destination),pagesize=A4,pageCompression=1)
    c.setTitle("Skill-S 与 SkillOpt 的配对实验")
    c.setAuthor("Skill-S")
    s=Sheet(c,page_count(study))
    summary_page(s,study)
    c.showPage()
    s.start(page_number(study,"primary"),"Skill-S 与 SkillOpt","第一组测试   /   TSP、CVRP、bin packing 各 40 个 instances")
    d=study["primary_delta"]; wins=sum(x>0 for x in study["primary_seeds"].values())
    s.focus(137,f"完整搜索后，普通 Skill-S 的平均 set score 比 SkillOpt {word_delta(d)}。在三个 training seeds 中，Skill-S 有 {wins} 个得分更高。")
    y=s.heading(221,"三种问题上的表现与训练开销")
    vals=[[r[0],*[f"{x:.2f}" for x in r[1:]]] for r in study["rows"]]
    s.table(y,["方法","set","单份","互补","TSP","CVRP","BP","训练 M"],
            vals,[WIDTH-7*53,53,53,53,53,53,53,53],highlight=(0,),step=26)
    y=s.para(400,"分数越高越好。BP 是 bin packing。训练 M 表示每种方法单独训练所用的输入和输出 tokens（百万），包含共同初始化。",size=9.3,color=SOFT,leading=14)
    y=s.heading(y+32,"一个 instance 怎样算分")
    y=s.para(y,"训练结束后锁定三份 skill 文字。agent 用每份 skill 为每个问题从头写三次 heuristic，每次两稿，在 design instances 上选一稿。对一个测试 instance，先平均 A 的三次分数，再同样算出 B、C，取三份里最高的分。所有 instances、三个 seeds 的平均就是 set score。")
    y=s.para(y+9,"“单份”是假设只能固定用一份 skill 时，其中最好的平均分；“互补”是 set 减去单份。0 分等于固定 reference heuristic，较短的路线或较少的 bins 得分更高；无效结果计 -100。")
    y=s.heading(y+33,"两个改法带来了什么")
    y=s.para(y,f"24+12 版先生成 24 个候选位置，从中挑 6 份 skill，各多评估两次，再保留 3 份。双方都按此分配预算时，Skill-S 比 SkillOpt {word_delta(study['secondary_delta'])}。")
    y=s.para(y+8,f"action 版把“换一个动作后最终成本怎么变”给提出 skill 的 agent。它在开发试验比普通 Skill-S {word_delta(study['actionpilot']['delta'])}；在独立测试上，比完整 SkillOpt {word_delta(study['action_delta'])}。")
    y=s.heading(y+27,"训练设置")
    y=s.para(y,"每次从相同三份 skill 开始。Skill-S 用 CS 补足弱项，用 LS 修改已有 skill。SkillOpt 用微软公开的 trainer 分别改进三份文字，启用 fast 和 slow/meta 更新。这里把原版 trainer 接到我们的任务与 evaluator 上。双方共用 84 个 design、36 个 selection instances，每个 seed 各有 36 个训练位置。",size=10,leading=15)
    if y>770:raise ValueError(f"Page 1 overflow: {y}")
    c.showPage()
    s.start(page_number(study,"followup"),"改变 set 的选法与训练反馈","第二组测试   /   另取 120 个新 instances，并重新生成 heuristic")
    hy=study["results"]["Hybrid"]; te=study["results"]["Team-native"]
    s.focus(137,f"以完整 SkillOpt 为同一个对照，Hybrid 的平均 set score {word_delta(hy[1])}，Team-native {word_delta(te[1])}。这组测试分数应在本页内比较。")
    y=s.heading(220,"各方法与本页完整 SkillOpt 的分差")
    base=study["baseline"]; rows=[["SkillOpt",f"{base['set']:.2f}","基准","-","-","-",f"{base['gain']:.2f}"]]
    for m,(v,d,seed,ci) in study["results"].items():
        rows.append([m,f"{v['set']:.2f}",f"{d:+.2f}",*[f"{seed[str(k)]:+.2f}" for k in SEEDS],f"{v['gain']:.2f}"])
    y=s.table(y,["方法","set","平均分差","seed 101","seed 102","seed 103","互补"],rows,
              [WIDTH-6*64,64,64,64,64,64,64],step=25,highlight=(0,))
    y=s.para(y+10,f"分差的配对 95% 区间：Hybrid [{hy[3][0]:+.2f}, {hy[3][1]:+.2f}]；Team-native [{te[3][0]:+.2f}, {te[3][1]:+.2f}]。区间只反映在这三次训练和这些已生成代码下抽到不同 instances 的波动。",size=9.7,color=SOFT,leading=15)
    y=s.heading(y+31,"两种改法")
    y=s.para(y,"Hybrid 复用 SkillOpt 的全部候选和训练分数，用本地规则重新选出三份互补的文字。工作发生在选 set 的步骤，没有额外的模型训练调用。")
    changed=sum(not v for row in study["unchanged"].values() for v in row)
    y=s.para(y+8,f"Team-native 先固定一份原版 skill，再训练另两份；反馈告诉 agent 它在哪些 instances 上超过已有队友。最终九个位置（三个 seeds 各三份）中，有 {changed} 份文字和完整 SkillOpt 不同。")
    y=s.heading(y+31,"模型预算")
    rows=[]
    for m,tr,ts in study["budgets"]:
        rows.append([m,str(tr["operator"]),str(tr["heuristic"]),f"{(tr['input']+tr['output'])/1e6:.2f}",
                     str(ts["heuristic"]),f"{(ts['input']+ts['output'])/1e6:.2f}"])
    y=s.table(y,["方法","改 skill 调用","写代码调用","训练 M","测试调用","测试 M"],rows,
              [WIDTH-5*77,77,77,77,77,77],step=22,fs=9.3)
    y=s.para(y+10,f"每行是单独运行的成本；M 为百万 tokens。Hybrid 和 SkillOpt 的训练实际只付一遍。两者新测试合计实际请求 {study['hybrid_new']} 次；Team-native 复用同位置相同 skill 的对照结果，再增加 {study['team_new']} 次测试调用。逐个 instance 取最高分，代表可以试遍 set 的覆盖能力。",size=9.5,color=SOFT,leading=14.8)
    if study.get("replay"):
        y=s.heading(y+21,"还是那 36 道 selection 题，换掉训练时的代码会怎样？")
        a=study["replay"]["同候选比较"]["Hybrid"];b=study["replay"]["同候选比较"]["SkillOpt"]
        old=a["learned_selection_code"]-b["learned_selection_code"];fresh=a["new_code_same_selection"]-b["new_code_same_selection"]
        y=s.para(y,f"用训练时的代码，Hybrid 比完整 SkillOpt 高 {old:.2f} 分。把相同的 skill 文字交给新 agent 重写代码，再做相同的题，差距缩小到 {fresh:.2f} 分。",size=9.6,leading=15)
    if y>771:raise ValueError(f"Page 2 overflow: {y}")
    c.showPage()
    if study.get("replica"):
        replication_page(s,study)
        c.showPage()
    if study.get("example"):
        example_page(s,study)
        c.showPage()
    if study.get("format_control"):
        format_page(s,study)
        c.showPage()
    if study.get("gap"):
        gap_page(s,study)
        c.showPage()
    c.save()


def replication_page(s,study):
    r=study["replica"]
    v=r["set_delta"]; initial=study["results"]["Hybrid"][1]
    wins=sum(x>0 for x in r["delta_by_seed"].values())
    losses=sum(x<0 for x in r["delta_by_seed"].values())
    s.start(page_number(study,"replica"),"换三个训练 seeds 再试","第三组测试   /   独立训练，使用 120 个新 instances 与同一组 SkillOpt 作对照")
    s.focus(137,f"之前 Hybrid 的分差为 {initial:+.3f} 分。重新训练后，平均分差为 {v:+.3f} 分，其中 {wins} 次更高，{losses} 次更低。")
    y=s.heading(218,"每次训练出来的 set，比同一次训练的 SkillOpt 高多少？")
    arms=r["arms"]; baseline=arms["SkillOpt"][0]["set"]
    rows=[]; intervals=[]
    for m,(score,deltas,ci,tr,ts) in arms.items():
        diff=score["set"]-baseline
        rows.append([m,f"{score['set']:.2f}",f"{diff:+.3f}" if deltas else "基准",
                     *[f"{deltas[str(k)]:+.2f}" if deltas else "—" for k in (201,202,203)],
                     f"{score['gain']:.2f}"])
        if ci:
            intervals.append(f"{m} [{ci[0]:+.3f}, {ci[1]:+.3f}]")
    y=s.table(y,["方法","set","平均分差","seed 201","seed 202","seed 203","互补"],rows,
              [WIDTH-6*64,64,64,64,64,64,64],step=24,fs=9.5,highlight=(0,))
    y=s.para(y+8,"分差的配对 95% 区间："+"；".join(intervals)+"。区间反映这三个 seeds 和已生成代码下，换一批 instances 带来的波动。",size=9.3,color=SOFT,leading=14)
    y=s.heading(y+27,"每种方法的三个问题分数和模型预算")
    rows=[]
    for m,(score,deltas,ci,tr,ts) in arms.items():
        rows.append([m,*[f"{score['by_family'][f]:.2f}" for f in ("tsp","cvrp","bp")],
                     f"{(tr['input']+tr['output'])/1e6:.2f}",f"{(ts['input']+ts['output'])/1e6:.2f}"])
    y=s.table(y,["方法","TSP","CVRP","bin packing","训练 M","测试 M"],rows,
              [WIDTH-5*72,72,72,72,72,72],step=23,fs=9.5)
    y=s.para(y+8,"M 是单独运行各方法所用的百万 tokens。SkillOpt 和 Hybrid 共用同一批训练候选；同位置的相同 skill 在配对测试中共用相同的代码。",size=9.4,color=SOFT,leading=14)
    y=s.heading(y+26,"怎样理解这次复验")
    y=s.para(y,f"训练题沿用原来的 84 个 design 和 36 个 selection instances；换训练 seeds，并换一组测试题和新代码。Hybrid 仍用同一条规则选 set，每次从 SkillOpt 的三份文字中分别换了 {'、'.join(str(n) for n in r['swaps'])} 份。",size=10,leading=15)
    if "开放格式 Skill-S" in arms:
        note=f"新旧格式用相同 seeds 重新训练后的直接对照见第 {page_number(study,'format_control')} 页。" if study.get("format_control") else "这张表先给出与完整 SkillOpt 的对照。"
        y=s.para(y+5,"开放格式 Skill-S 沿用 CS 和 LS，允许 skill 写出问题名、公式或伪代码，也放宽了长度。"+note,size=10,leading=15)
    if r.get("team_gate")=="fail":
        y=s.para(y+5,"Team-native 在第二组测试没有满足预定复验条件（平均领先，且至少两次训练领先），因此这组没有重新训练 Team-native。",size=9.6,leading=14)
    if y>772:raise ValueError(f"Page 3 overflow: {y}")


def example_page(s,study):
    data=study["example"];p=data["pilot"];r=data["replica"]
    d=p["mean_delta"];win=sum(v>0 for v in p["deltas"])
    s.start(page_number(study,"example"),"在 skill 里写入一个决策例子","Example   /   把训练里真实出现的一次选择写进 skill，再交给 agent")
    decision="达到复验门槛" if data["gate"]=="pass" else "没有达到复验门槛"
    s.focus(137,f"开发试验中，Example 的 set score 比完整 SkillOpt {word_delta(d)}，三个训练 seeds 赢了 {win} 个。预定条件是平均至少领先 0.50 分、至少赢两次。这次{decision}。")
    y=s.heading(219,"完整 SkillOpt 与 Example 的分数")
    vals=[]
    seed_scores=p["methods"]
    for m in ("SkillOpt","Example"):
        sc=[seed_scores[m][str(k)]["oracle"] for k in SEEDS]
        vals.append(["开发 / "+m,*[f"{v:.2f}" for v in sc],f"{fmean(sc):.2f}","基准" if m=="SkillOpt" else f"{d:+.3f}"])
    if r:
        for m in ("SkillOpt","Example"):
            sc=[r["per_training_seed"][m][str(k)]["set"] for k in (201,202,203)]
            vals.append(["复验 / "+m,*[f"{v:.2f}" for v in sc],f"{fmean(sc):.2f}",
                         "基准" if m=="SkillOpt" else f"{r['paired_set_delta_Example_minus_SkillOpt']:+.3f}"])
    y=s.table(y,["测试 / 方法","训练 1","训练 2","训练 3","平均 set","对照分差"],
              vals,[WIDTH-5*65,65,65,65,65,65],step=24,highlight=(1,3))
    y=s.para(y+8,"开发用 seeds 101、102、103，36 个全新开发 instances，每个问题各 12 个，每份 skill 从头写两次 heuristic。表内均先对同一份 skill 的重复分数取平均，再逐题从三份中选最高。",size=9.6,leading=14)
    if r:
        ci=r["conditional_paired_case_interval_95"]
        y=s.para(y+5,f"复验用 seeds 201、202、203，沿用第三组的 120 个测试 instances 和完整 SkillOpt。每份 skill 从头写三次。配对分差的 95% 区间为 [{ci[0]:+.3f}, {ci[1]:+.3f}]，条件是这三次训练和生成的代码。",size=9.6,leading=14)
    elif data["gate"]=="fail":
        y=s.para(y+5,"按事先定下的规则，开发试验未达到门槛就停止；本页只有开发试验成绩。",size=9.6,leading=14)
    y=s.heading(y+23,"相同的 36 个训练位置怎样使用？")
    y=s.para(y,"Example 复用 SkillOpt 早期的 27 个位置，给三份文字各写一个真实例子，用 3 个位置评价修改稿。余下 6 个位置把原文、修改稿各重新生成一次，供训练时挑选组合。完整 SkillOpt 用 36 个位置走完原有的 fast 和 slow 更新。",size=10,leading=15)
    y=s.heading(y+24,"预算")
    rows=[]
    for title,b in [("开发",data["budget"])]+([("复验",r["budget"])] if r else []):
        for m,source in (("SkillOpt","Native train"),("Example","Example train")):
            tr=b[source];ev=b[m+" readout"]
            rows.append([title+" / "+m,str(tr["operator"]+tr["heuristic"]),
                         f"{(tr['input']+tr['output'])/1e6:.2f}",str(ev["heuristic"]),
                         f"{(ev['input']+ev['output'])/1e6:.2f}"])
    y=s.table(y,["测试 / 方法","训练调用","训练 M","测试调用","测试 M"],rows,
              [WIDTH-4*81,81,81,81,81],step=23)
    t=study["ledger_snapshot"]["total"]
    y=s.para(y+10,f"上表给双方各算自己的完整开销；M 是百万 tokens。整项研究从一开始至本报告，所有测试组、试验和开发诊断合计实际记录 {t['calls']:,} 次成功调用、{t['total_tokens']:,} tokens。复用的请求只计一次，详细账目见同目录的 physical-budget.json。",size=9.6,color=SOFT,leading=14.5)
    if y>772:raise ValueError(f"Example page overflow: {y}")


def chart_formats(s,y,curves):
    """Step curves measured at complete groups of three training opportunities."""
    colors={"original":HexColor("#9A520D"),"open":ACCENT}
    values=[v for series in curves.values() for curve in series for v in curve]
    if not values or any(not math.isfinite(v) for v in values):
        raise ValueError("Invalid values in matched training curves")
    if any(len(curve)!=12 for series in curves.values() for curve in series):
        raise ValueError("Incomplete matched training curve")
    increment=max(1,math.ceil((max(values)-min(values))/4))
    low=math.floor(min(values)/increment)*increment
    high=max(low+increment,math.ceil(max(values)/increment)*increment)
    step=(WIDTH-24)/2
    for idx,title in enumerate(("当轮保留的 set","截至当轮最好的 set")):
        left=LEFT+(step+24)*idx+23;right=left+step-29
        top=y+22;bottom=y+100
        def plot_y(v):return bottom-(v-low)*(bottom-top)/(high-low)
        s.label(left,y+8,title,10.2)
        for tick in range(low,high+1,increment):
            ty=plot_y(tick)
            s.line(ty,left,right,col=RULE)
            s.label(left-4,ty+3,str(tick),8,SOFT,"right")
        for k in (3,12,24,36):
            x=left+(k-3)/33*(right-left)
            s.label(x,bottom+13,str(k),8,SOFT,"center")
        for name in ("original","open"):
            c=s.c;c.saveState()
            c.setStrokeColor(colors[name]);c.setLineWidth(1.4)
            if name=="original":c.setDash(4,2)
            pts=curves[name][idx];line=c.beginPath()
            line.moveTo(left,H-plot_y(pts[0]))
            for j,(prev,v) in enumerate(zip(pts,pts[1:]),start=1):
                x=left+j*(right-left)/11
                line.lineTo(x,H-plot_y(prev));line.lineTo(x,H-plot_y(v))
            c.drawPath(line);c.restoreState()
    s.label(LEFT+75,y+135,"橙色虚线   旧格式",9,colors["original"])
    s.label(LEFT+207,y+135,"绿色实线   开放格式",9,colors["open"])
    s.label(RIGHT,y+135,"横轴为累计候选位置",8.5,SOFT,"right")
    return y+141


def format_page(s,study):
    f=study["format_control"];q=f["contrasts"]["open_minus_original"]
    d=q["set_delta"];wins=sum(x>0 for x in q["delta_by_seed"].values())
    s.start(page_number(study,"format_control"),"同一个 Skill-S，换一种写法","格式对照   /   使用第三组的训练 seeds 201、202、203 和 120 个测试 instances")
    s.focus(137,f"只更换给 agent 的 skill 写作要求，其余训练和评估规则相同。开放格式的平均 set score 比旧格式{word_delta(d)}；三次重新训练，开放格式赢了 {wins} 次。")
    y=s.heading(218,"相同 seeds、相同 evaluator，新旧格式差多少？")
    names={"original":"旧格式 Skill-S","open":"开放格式 Skill-S","native":"完整 SkillOpt"}
    rows=[[names[key],*[f"{f['by_seed'][key][str(k)]['set']:.2f}" for k in (201,202,203)],
           f"{f['means'][key]['set']:.2f}",f"{f['means'][key]['gain']:.2f}"] for key in names]
    rows.append(["开放减旧格式",*[f"{q['delta_by_seed'][str(k)]:+.2f}" for k in (201,202,203)],
                 f"{d:+.3f}",f"{f['means']['open']['gain']-f['means']['original']['gain']:+.2f}"])
    y=s.table(y,["方法","seed 201","seed 202","seed 203","平均 set","互补"],rows,
              [WIDTH-5*68,68,68,68,68,68],step=22,fs=9.5,highlight=(3,))
    ci=q["conditional_case_interval_95"];fam=q["delta_by_family"]
    y=s.para(y+7,f"开放减旧格式的配对 95% 区间为 [{ci[0]:+.3f}, {ci[1]:+.3f}] 分，只反映固定训练和代码后的 instance 抽样波动。分问题看，TSP {fam['tsp']:+.2f}，CVRP {fam['cvrp']:+.2f}，bin packing {fam['bp']:+.2f}。",size=9.6,leading=15)
    y=s.heading(y+26,"训练中，set 的分数是怎样变化的？")
    y=chart_formats(s,y,f["curves"])
    y=s.para(y+4,"每 3 个候选位置测一次。纵轴为 36 个 selection instances 上的 set score，曲线平均三次训练。右图记录每次训练到当时为止的最高分，因此只能上升或持平。上表的分数来自另外的测试 instances，且由 agent 重新写代码。",size=9.5,leading=14)
    y=s.heading(y+25,"到底改了什么？")
    y=s.para(y,"旧格式要求 100–240 个英文词，禁止写问题名；开放格式允许问题名、公式、伪代码或例子，也提高了生成候选文字的输出上限。它们同时改变，因此分差衡量的是整套写作要求。两边仍是三份 skill，36 个候选位置，CS 和 LS 操作以及数据都相同。",size=10,leading=15)
    tr=f["costs"];stats=[]
    for key in ("original","open"):
        a=tr[key+"-training"];b=tr[key+"-test"]
        stats.append(f"{names[key]}训练 {(a['input']+a['output'])/1e6:.2f} M、测试 {(b['input']+b['output'])/1e6:.2f} M")
    y=s.para(y+8,"；".join(stats)+"。M 为百万 tokens，包括输入和输出。",size=9.5,color=SOFT,leading=14)
    if y>772:raise ValueError(f"Format page overflow: {y}")


def summary_page(s,study):
    s.start(1,"Skill-S 超过 SkillOpt 了吗？","结果摘要   /   一份 skill 是给 agent 写 heuristic 的文字；一个 set 包含三份 skill")
    native={}
    f=study.get("format_control");r=study.get("replica");g=study.get("gap");ex=study.get("example")
    native["普通 Skill-S"]=(study["primary_delta"],f["contrasts"]["original_minus_native"]["set_delta"] if f else None)
    native["开放格式 Skill-S"]=(None,f["contrasts"]["open_minus_native"]["set_delta"] if f else None)
    native["Hybrid"]=(study["results"]["Hybrid"][1],r["set_delta"] if r else None)
    native["Team-native"]=(study["results"]["Team-native"][1],
                        (r["arms"]["Team-native"][0]["set"]-r["means"]["SkillOpt"]["set"])
                        if r and "Team-native" in r["arms"] else None)
    if ex and ex["replica"]:
        native["Example"]=(None,ex["replica"]["paired_set_delta_Example_minus_SkillOpt"])
    if g and g["confirmation"]:
        native["Gap Skill-S"]=(None,g["confirmation"]["contrasts"]["gap_minus_native"]["set_delta"])
    both=[m for m,(a,b) in native.items() if a is not None and b is not None and min(a,b)>0]
    claim=("两批训练 seeds 的平均分都超过完整 SkillOpt 的方法是 "+"、".join(both)+"。"
           if both else "这些比较里，还没有一个方法在两批独立训练 seeds 上都获得更高的平均 set score。")
    s.focus(137,f"第一轮普通 Skill-S 比完整 SkillOpt {word_delta(study['primary_delta'])}。"+claim)
    y=s.heading(219,"把训练完的 skill 交给新 agent，测试分差是多少？")
    rows=[[m,*["—" if x is None else f"{x:+.3f}" for x in (a,b)]] for m,(a,b) in native.items()]
    y=s.table(y,["方法","训练 seeds 101–103","训练 seeds 201–203"],rows,
              [WIDTH-2*145,145,145],step=23,fs=10)
    y=s.para(y+9,"每格是该方法减去同批测试的完整 SkillOpt；正数代表领先，横线代表没有这项正式比较。普通 Skill-S 和 Hybrid 在第一列使用了不同测试题，各行只与自己的 SkillOpt 对照。",size=9.8,leading=15)
    y=s.heading(y+27,"怎样判断一个 set 有用")
    y=s.para(y,"同一题上，agent 分别用 A、B、C 写 heuristic。先平均每份 skill 多次写代码的成绩，再从 A、B、C 中取最高分。逐题取最高的平均叫 set score。它比固定使用最好一份 skill 多出的分数，就是本报告的互补收益。",size=10.6,leading=16)
    if f:
        base=f["means"]["native"];plain=f["means"]["original"]
        y=s.para(y+5,f"在 seeds 201–203，普通 Skill-S 的互补收益是 {plain['gain']:.2f}，SkillOpt 是 {base['gain']:.2f}；但最后的 set score 分别是 {plain['set']:.2f} 和 {base['set']:.2f}。多份 skill 一起用能补回一些分，这个补益仍不足以弥补单份 skill 的差距。",size=10.2,leading=15)
    if study.get("replay"):
        a=study["replay"]["主实验"]["Skill-S"];b=study["replay"]["主实验"]["SkillOpt"]
        y=s.heading(y+27,"一个观察解释了为什么要重新写代码")
        y=s.para(y,f"固定同样的 36 道 selection 题。用训练时选中的代码，普通 Skill-S 是 {a['learned_selection_code']:.2f} 分，SkillOpt 是 {b['learned_selection_code']:.2f} 分。原文字交给新 agent 后，分别变成 {a['new_code_same_selection']:.2f} 和 {b['new_code_same_selection']:.2f} 分。训练时挑到好代码，并不能保证这份文字下次还能指导出同样好的代码。",size=10.3,leading=15.6)
    t=study["ledger_snapshot"]["total"]
    y=s.heading(y+27,"总开销")
    y=s.para(y,f"全套研究在同一账本中记录了 {t['calls']:,} 次成功模型调用、{t['total_tokens']:,} tokens。包含开发试验、正式测试和诊断；复用的调用只计一次。各方法独立运行的开销列在后面对应页。",size=10.4,leading=15)
    if y>772:raise ValueError(f"Summary page overflow: {y}")


def gap_page(s,study):
    data=study["gap"];diag=data["diagnosis"];pilot=data["pilot"];full=data["confirmation"]
    d=pilot["contrasts"]["gap_minus_original"];wins=sum(x>0 for x in d["delta_by_seed"].values())
    s.start(page_number(study,"gap"),"把搜索机会给更可能改善的问题","Gap Skill-S   /   只改变 CS 和 LS 下一轮优先关注哪些训练题")
    if full:
        result=full["contrasts"]["gap_minus_native"]
        text=f"先通过了开发门槛。在另一批全新的 120 个测试 instances 上，Gap Skill-S 平均比完整 SkillOpt {word_delta(result['set_delta'])}。"
    else:
        reason="通过门槛，正式复验结果尚未生成" if pilot["advance"] else "没有达到复验门槛，此分支在开发阶段停止"
        text=f"36 个新开发 instances 上，Gap Skill-S 平均比普通 Skill-S {word_delta(d['set_delta'])}，三个训练 seeds 赢了 {wins} 个。{reason}。"
    s.focus(137,text)
    y=s.heading(218,"之前的策略把搜索机会用在哪里？")
    rounds=diag["rounds"];focus=diag["old_lowest"]["bp"]
    y=s.para(y,f"普通 Skill-S 的训练中，{rounds} 轮里 bin packing 都是平均分最低的问题，{3*rounds} 个候选中有 {2*focus} 个因此优先关注它。但在反复评估相同的 28 个训练 instances 时，{diag['bp_observations']} 次逐题记录中有 {diag['bp_equal_reference']} 次已经与 best fit 同分。低分有时意味着参考算法本身就强。",size=10.2,leading=15)
    y=s.para(y+6,"新规则先问：之前试过但没保留的候选，有没有在某些题上超过当前 set？有这种证据，就给相应的问题更多搜索机会。训练用相同实例、相同 CS / LS、相同候选数。",size=10.2,leading=15)
    y=s.heading(y+25,"同一批题上的实际对照")
    names={"original":"普通 Skill-S","gap":"Gap Skill-S","native":"完整 SkillOpt"}
    rows=[]
    for label,rep,ss,anchor in [("开发",pilot,(101,102,103),"original")]+([("正式",full,(201,202,203),"native")] if full else []):
        for k in ("original","gap","native"):
            if k not in rep["means"]:continue
            v=rep["means"][k]["set"];delta=v-rep["means"][anchor]["set"]
            rows.append([label+" / "+names[k],*[f"{rep['by_seed'][k][str(n)]['set']:.2f}" for n in ss],
                         f"{v:.2f}","基准" if k==anchor else f"{delta:+.3f}"])
    y=s.table(y,["数据 / 方法","训练 1","训练 2","训练 3","平均 set","对照分差"],rows,
              [WIDTH-5*67,67,67,67,67,67],step=22,fs=9.5)
    y=s.para(y+7,"开发用 seeds 101–103、每个 seed 12 个训练位置、每份 skill 两次独立搜索。预先要求比普通 Skill-S 至少高 0.50 分，且三个 seeds 中至少两个领先，才做正式测试。",size=9.5,leading=14)
    if full:
        ci=result["conditional_case_interval_95"]
        y=s.para(y+5,f"正式测试用 seeds 201–203，每次 36 个训练位置，每份 skill 独立搜索三次。这里单独生成了 120 道新题并重新写代码。Gap 减完整 SkillOpt 的配对 95% 区间为 [{ci[0]:+.2f}, {ci[1]:+.2f}]，条件是这三次训练和这些程序。",size=9.5,leading=14)
    y=s.heading(y+25,"各方法的模型预算")
    rows=[]
    for label,rep in [("开发",pilot)]+([("正式",full)] if full else []):
        for k in ("original","gap","native"):
            if k not in rep["means"]:continue
            a=rep["costs"][k+"-training"];b=rep["costs"][k+"-test"]
            rows.append([label+" / "+names[k],str(a["operator"]+a["heuristic"]),
                         f"{(a['input']+a['output'])/1e6:.2f}",str(b["heuristic"]),f"{(b['input']+b['output'])/1e6:.2f}"])
    y=s.table(y,["数据 / 方法","训练调用","训练 M","测试调用","测试 M"],rows,
              [WIDTH-4*77,77,77,77,77],step=20,fs=9.2)
    y=s.para(y+5,"M 为百万 tokens。每行计入该方法单独运行所需的共同初始化和测试。",size=9,color=SOFT,leading=13)
    if y>772:raise ValueError(f"Gap page overflow: {y}")


def main():
    data=load_study()
    OUT.parent.mkdir(parents=True,exist_ok=True)
    temp=OUT.with_suffix(".pending.pdf")
    draw(data,temp)
    pages=PdfReader(str(temp)).pages
    if (len(pages)!=page_count(data) or "SkillOpt" not in pages[0].extract_text()
            or "Team-native" not in pages[page_number(data,"followup")-1].extract_text()
            or (data["example"] and "Example" not in pages[page_number(data,"example")-1].extract_text())
            or (data["format_control"] and "Skill-S" not in pages[page_number(data,"format_control")-1].extract_text())
            or (data["gap"] and "Gap Skill-S" not in pages[page_number(data,"gap")-1].extract_text())):
        raise ValueError("Failed PDF text/page verification")
    manifest=OUT.parent/"physical-budget.json"
    manifest.with_suffix(".pending.json").write_text(json.dumps(data["ledger_snapshot"],ensure_ascii=False,indent=2)+"\n")
    manifest.with_suffix(".pending.json").replace(manifest)
    temp.replace(OUT)
    print(OUT)


if __name__=="__main__":
    main()
