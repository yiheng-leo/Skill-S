"""Export a command-line arithmetic check. No raw generations, solutions or credentials."""
import csv,json,tempfile,subprocess,sys,zipfile,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
P=ROOT/'forward-study'
read=lambda p:json.loads(p.read_text())
def main():
    info=read(P/'comparison.json')
    with tempfile.TemporaryDirectory() as d:
        d=Path(d)
        (d/'verify.py').write_bytes((HERE/'verify_forward.py').read_bytes())
        (d/'means.json').write_text(json.dumps({m:dict(v,worst_fifth=v['worst'],within_family_gain=v['within']) for m,v in info['means'].items()},indent=2))
        (d/'README.md').write_text("""# Two new panels, six seeds, four sets
Run python3 verify.py after extracting this folder. Standard library only. Reconstructs all score means and the leave-one-implementation-out gain. This is a score audit. Regenerating LLM calls would require the original evaluation harness and provider.

set = line-edit Skill-S, native = SkillOpt with the precision adapter, initial = unchanged starters, individual = same Skill-S final pool ranked by individual scores. Seed 501, 502 and 503 share panel 501. Seed 601, 602 and 603 share panel 601. Each integer case index is unique within its panel. Size is the binary small/large flag. Slot is zero-based, draw is one-based. The hash identifies the complete text, which is omitted here. Higher scores are better, -100 denotes an error. Repeated outcomes from a program are dependent. Interpret uncertainty at the training-run level.
""")
        for f in ('comparison.json','stats.json','protocol.md','costs.json','curves.json','edit-audit.json','bp-decisions.json'):
            (d/f).write_bytes((P/f).read_bytes())
        with (d/'case_scores.csv').open('w',newline='') as stream:
            w=csv.writer(stream);w.writerow(['block','seed','method','family','group','size','case','slot','document_hash','draw','score'])
            for b in ('501','601'):
                block=P/('cohort-'+b)
                panel=read(block/'instances.json')
                for m,data in read(block/'scores.json')['results'].items():
                    for s,rr in data.items():
                        for r in rr:
                            for k,(v,c) in enumerate(zip(r['scores'],panel,strict=True)):
                                w.writerow([b,s,m,c['family'],c['group'],c['size'],k,r['slot'],r['skill_sha'],r['rep'],v])
        subprocess.run([sys.executable,'-B',str(d/'verify.py')],check=True)
        with zipfile.ZipFile(P/'numbers.zip','w',zipfile.ZIP_DEFLATED) as z:
            for f in sorted(d.iterdir()):z.write(f,f.name)
if __name__=='__main__':main()
