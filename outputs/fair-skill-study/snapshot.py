"""Local-only, immutable version snapshots. The experiment folder itself stays untouched."""
import hashlib, sys, os, json, re, tempfile, shutil, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
WORK=ROOT.parents[1]/'work'
REPO=Path(__file__).resolve().parents[2]
OUT=ROOT/'snapshots'
SECTIONS={'neutral-study':'neutral-skills','free-study':'free','stable-study':'stable-study','forward-study':'forward-study','mechanism-study':'mechanism-study','confirm-study':'confirm-study'}
def pack(part):
    assert part in ('base','replication')
    tag='2026-12-13-'+part
    OUT.mkdir(exist_ok=True)
    dest=OUT/(tag+'.zip')
    if dest.exists():print('Existing snapshot unchanged',dest);return
    assert shutil.disk_usage(ROOT).free>40.15*2**30
    targets={}
    def put(ref,leaf):
        assert ref.is_file() and not ref.is_symlink(),ref
        if leaf in targets:assert targets[leaf]==ref
        targets[leaf]=ref
    def local(p):put(p,'study/'+p.relative_to(ROOT).as_posix())
    for p in [*ROOT.glob('*.py'),*(ROOT/'reading').glob('*.py')]:local(p)
    for f in ('instances.json','starters.json','neutral-study/locked.json','neutral-study/common.json','neutral-study/protocol.md','wiki-study/decision.md','forward-study/protocol.md','mechanism-study/plan.md'):local(ROOT/f)
    # Dependencies from our own project. No credential materials, API bodies, raw model prompts or private baseline code.
    for p in (REPO/'src/skill_s').glob('*.py'):put(p,'project-src/skill_s/'+p.name)
    for name in ('wasm_cpython.py','wasm_node.py','wasmtools/runner.mjs'):put(WORK/name,'local-tools/'+name)
    selected=list(SECTIONS)[:-1] if part=='base' else ['confirm-study']
    for name in selected:
        p=ROOT/name
        assert len(list(p.glob('cohort-*/scores.json')))==2
        for f in p.iterdir():
            if f.suffix in {'.md','.json','.csv'} and f.is_file():local(f)
        for cohort in p.glob('cohort-*'):
            for f in cohort.iterdir():
                if f.suffix=='.json':local(f)
        folder=ROOT/SECTIONS[name]
        for q in folder.glob('seed-*'):
            for pattern in ('state.json','final.json','set/final.json','set/state.json','chain-*/final.json','chain-*/history.json','chain-*/config.json'):
                for f in q.glob(pattern):local(f)
    if part=='base':
        for f in ('reading/mechanism-review.md','reading/evidence.json','reading/development.md','reading/fallback.md','reading/repeatable-parents.json','wiki-study/diagnostics/audit.json','reading/README.md'):local(ROOT/f)
    if part=='replication':
        for f in ('VERSIONS.md','reading/three-chances.md','reading/three-chances.json','reading/confirm-review.md','reading/confirmation-loss.md','reading/protected-choice.json','reading/deep-gepa.md','reading/deep-eoh-s.md','reading/deep-skillopt.md','reading/development.md','reading/mechanism-review.md','reading/README.md','confirm-study/report-zh.pdf','confirm-study/numbers.zip','forward-study/numbers.zip','forward-study/report-zh.pdf'):
            local(ROOT/f)
        assert len(list((ROOT/'resilience-study').glob('*/cohort-*/scores.json')))==6
        for f in (ROOT/'resilience-study').rglob('*'):
            if f.is_file() and 'program-scores' not in f.parts and f.suffix in {'.json','.md','.csv'}:local(f)
    deps={'provider':'Local CityU gateway required for live inference. Credentials and payment information are not included.',
          'SkillOpt_commit':'1729976294d07511131d391063da5fce22353d60','scope':selected,
          'external_sha256':{str(f.relative_to(WORK)):hashlib.sha256(f.read_bytes()).hexdigest() for f in (WORK/'real_run/backend.py',WORK/'smoke_compare/cityu.py',WORK/'wasmtools/python312.wasm')}}
    hashes={}
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        temp=Path(d)/'snapshot.zip'
        with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for name,path in sorted(targets.items()):
                blob=path.read_bytes()
                if re.search(rb'(?i)(?:gh[pousr]_[0-9a-z]{25,}|sk-[a-z0-9_-]{24,}|bearer [0-9a-z_-]{25,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)',blob):raise ValueError('Unreviewed credential pattern in '+name)
                hashes[name]=hashlib.sha256(blob).hexdigest()
                z.writestr(name,blob)
            z.writestr('manifest.json',json.dumps(dict(**deps,sha256=hashes),indent=1))
        with zipfile.ZipFile(temp) as z:
            assert z.testzip() is None
            for name,h in hashes.items():assert hashlib.sha256(z.read(name)).hexdigest()==h
        temp.rename(dest)
    sig=hashlib.sha256(dest.read_bytes()).hexdigest()
    dest.with_suffix('.sha256').write_text(sig+'  '+dest.name+'\n')
    print(dest.name,len(hashes),dest.stat().st_size,sig)
if __name__=='__main__':pack(sys.argv[1])
