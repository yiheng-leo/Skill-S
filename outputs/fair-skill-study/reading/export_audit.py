"""Create a small archive of anonymous numerical outcomes, without sources, credentials or prompts."""
import csv,json,zipfile,io,tempfile,subprocess,sys
from pathlib import Path
from evidence import HERE,ROOT,methods,compute,read
from equal_draws import hashval
def main():
    ev=compute()
    assert len(ev['seeds'])==6
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        (p/'verify_numbers.py').write_bytes((HERE/'verify_numbers.py').read_bytes())
        (p/'means.json').write_text(json.dumps({m:{k:x for k,x in v.items() if k in ('set','gain','within_family_gain','tsp','cvrp','bp','worst_fifth')}for m,v in ev['means'].items()},indent=1))
        with (p/'case_scores.csv').open('w',newline='') as fp:
            w=csv.writer(fp);w.writerow(['block','seed','method','family','group','size','case','slot','document_hash','draw','score'])
            for i in [301,401]:
                for m in methods:
                    d=ROOT/('free-study' if m=='free' else 'neutral-study')/f'cohort-{i}'
                    cases=read(d/('panel.json' if m=='free' else 'instances.json'))
                    raw=read(d/'scores.json')
                    frozen=read(d/'frozen.json')
                    assert raw['panel_hash']==hashval(cases)
                    for seed,rr in raw['results'][m].items():
                        for r in rr:
                            assert r['skill_sha']==hashval(frozen['docs'][m][seed][r['slot']])
                            for idx,(z,v) in enumerate(zip(cases,r['scores'],strict=True)):
                                w.writerow([i,seed,m,z['family'],z['group'],z['size'],idx,r['slot'],r['skill_sha'],r['rep'],v])
        (p/'README.md').write_text("""# Skill-S numerical audit

解压后在本目录运行 `python3 verify_numbers.py`。需要 Python 3.8 或以上，无需安装第三方库、API 或其他仓库。脚本从 case_scores.csv 开始重新计算整组分数、按问题平均、最差五分之一、两个互补增益和成对分差的 95% t 区间，并核对 means.json 中的数字。请保留 Python 的 assert 检查。

每行是一个方法、一次训练、一个成员、一次重新实现、一道测试题的分数。5 个方法 × 6 次训练 × 3 条 skill × 3 次实现 × 120 道题，共 32,400 行。block 与 case 合起来唯一标识测试题。每个 block 共用 120 道题。slot 是 0–2，draw 是 1–3。document_hash 相同表示文字相同。相同 seed、slot、draw、问题和文字可共享程序。每个问题的一份程序复用于该问题的 40 道题。

initial 为三个初始文档，native 为官方训练器适配本任务的 SkillOpt，skills 为结构化 Skill-S，individual 仅改变最后的组合选择，free 为全文重写。分数为 100 ×（参考成本 / 实际成本 − 1），失败保留 −100。每题先平均同一条的三次结果，再取三条中最高者，最后对题和 seed 平均。gain 相对于整个问题集只用一条，within_family_gain 相对于每个问题各固定一条，两者都允许事后知道测试结果。

This archive reproduces numerical aggregation from saved scores. It omits prompts, code, credentials, training data and model responses. It does not rerun training, certify underlying solver costs or establish independent trials per row. The unit for the paired interval is the training seed. Test panels and implementations are held fixed. Supplemental analyses are excluded.
""")
        r=subprocess.run([sys.executable,'-B',str(p/'verify_numbers.py')],check=True,capture_output=True,text=True)
        print(r.stdout.splitlines()[-1])
        with zipfile.ZipFile(ROOT/'Skill-S-numbers.zip','w',zipfile.ZIP_DEFLATED,compresslevel=6) as out:
            for f in sorted(p.iterdir()):out.write(f,'Skill-S-numbers/'+f.name)
if __name__=='__main__':main()
