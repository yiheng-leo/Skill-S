"""Create a local result snapshot. No model calls."""
from analyze_rounds import read,DIR,sha
import zipfile,hashlib,tempfile,sys,subprocess,re,os
from pathlib import Path
name='Skill-S-five-rounds-20261213.zip'
z=DIR.parent/name
assert not z.exists() and not Path(str(z)+'.sha256').exists()
objects={}
for pattern in ['*.py','*.csv','*.md','*.json','training.pdf','training.png','output/pdf/*.pdf','history/*/*/g5.json','program-scores/*.json']:
    for f in DIR.glob(pattern):
        if f.name not in ['health.json','read-progress.json']:
            objects[f.relative_to(DIR).as_posix()]=f.read_bytes()
for n,h in read('training-lock.json')['source'].items():
    if n.startswith(DIR.name+'/'):continue
    if n.endswith('.py') or n in ['wiki-study/decision.md','confirm-study/protocol.md','neutral-study/common.json']:
        assert sha(DIR.parent/n)==h
        objects['context/'+n]=(DIR.parent/n).read_bytes()
for key,data in objects.items():
    assert not re.search(br'(?:sk-[0-9A-Za-z_-]{24,}|gh[oaps]_[A-Za-z0-9]{30,}|BEGIN (?:RSA )?PRIVATE KEY|Authorization.{1,16}Bearer [a-zA-Z0-9_]{15,})',data),key
    assert not key.startswith('/') and '..' not in Path(key).parts
objects['manifest.sha256']=''.join(hashlib.sha256(data).hexdigest()+'  '+k+'\n' for k,data in sorted(objects.items())).encode()
with tempfile.TemporaryDirectory(dir=DIR.parent) as tmp:
    path=Path(tmp)/name
    with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as archive:
        for n,data in sorted(objects.items()):archive.writestr(f'{DIR.name}/{n}',data)
    with zipfile.ZipFile(path) as archive:
        assert not archive.testzip()
        archive.extractall(tmp)
    root=Path(tmp)/DIR.name
    for fn,b in objects.items():assert (root/fn).read_bytes()==b
    for script in ('verify_offline.py','verify_costs.py','inspect_results.py'):
        subprocess.run([sys.executable,'-B',script],cwd=root,check=True)
    os.chmod(path,0o600)
    path.rename(z)
Path(str(z)+'.sha256').write_text(sha(z)+'  '+z.name+'\n')
print(z.name,len(objects),z.stat().st_size,sha(z))
