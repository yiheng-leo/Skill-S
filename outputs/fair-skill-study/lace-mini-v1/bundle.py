"""Pack offline evidence only. No third-party sources, request cache or credentials."""
from pathlib import Path
import subprocess,sys,hashlib,tempfile,zipfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
target=ROOT/'Skill-S-LACE-pilots-20261213.zip'
paths=[]
for name in ('lace-mini-v1','mini-set-v1'):
    for f in (ROOT/name).rglob('*'):
        rel=f.relative_to(ROOT)
        if not f.is_file() or f.name=='health.json' or f.suffix not in ['.py','.md','.csv','.json','.pdf']:continue
        if len(rel.parts)>2 and rel.parts[1] not in ('trials','output'):continue
        paths.append(f)
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
    for f in sorted(paths):
        b=f.read_bytes()
        if f.suffix!='.pdf':
            for forbidden in [b'sk-'+b'proj-',b'gho'+b'_',b'Bearer'+b' ',b'cityu_llm'+b'_keys',b'/Users/']:
                assert forbidden not in b, (f.name,'private string')
        z.write(f,str(f.relative_to(ROOT)))
with tempfile.TemporaryDirectory() as d,zipfile.ZipFile(target) as z:
    assert z.testzip() is None
    z.extractall(d)
    for s in ('verify.py','audit.py'):
        subprocess.run([sys.executable,'-B',s],cwd=Path(d)/'lace-mini-v1',check=True)
sha=hashlib.sha256(target.read_bytes()).hexdigest()
target.with_suffix('.sha256').write_text(sha+'  '+target.name+'\n')
print(len(paths),target.name,target.stat().st_size,sha)
