"""One local publication step for the routing experiment. It never makes API calls."""
from pathlib import Path
from statistics import fmean
from contextlib import nullcontext
import sys,subprocess,tempfile,json,math,hashlib,os,zipfile,shutil,re
ROOT=Path(__file__).resolve().parent
OUT=ROOT.parents[3]/'output'
TMP=ROOT.parents[3]/'tmp'/'pdfs'/'routing-h20'
PDF=OUT/'pdf'/'Skill-S-routing-H20.pdf'
ZIP=OUT/'Skill-S-routing-H20.zip'
PDF_HOST=Path(os.environ.get('SKILL_S_PDF_PYTHON',sys.executable))
os.umask(0o077)
def read(p):return json.loads(p.read_text())
def near(x,y):assert math.isclose(x,y,rel_tol=1.e-10,abs_tol=1.e-8),(x,y)
def choose(p,q):return fmean(v for a,v in zip(p,q,strict=True)if a>=max(p)-1e-9)
def verify_for_report(seed,a):
    p=ROOT/f'runs/{seed}'/a
    assert read(p/'audit.json')['passed']
    freeze=read(p/'freeze.json');test=read(p/'readout.json')['results'];stats=read(p/'results.json')
    assert set(test)==set(freeze['jobs'])
    for mode,conf in freeze['plans'].items():
        for m,n in conf.items():
            name=m+'-'+str(n)
            refs=freeze['refs'][name];view=stats['scores'][name]
            assert len(refs)==3 and len(set(sum(refs,[])))==9
            assert stats['test_cost'][name]['test_calls']==360
            for penalty in (-100,0):
                scores=view[str(penalty)]
                for k,task in enumerate(['tsp','cvrp']):
                    def get(j,d,i):
                        v=test[refs[j][d]]['results'][task]['scores'][i]
                        return v if v!= -100 else penalty
                    av=[[fmean(get(j,d,i)for d in range(3))for i in range(40)]for j in range(3)]
                    best=fmean(max(vals)for vals in zip(*av))
                    fixed=max(map(fmean,av))
                    blind=choose([fmean(z for t in triplet for z in test[t]['selection'][k::2])for triplet in refs],list(map(fmean,av)))
                    progs=[];base=[]
                    for d in range(3):
                        visible=[[fmean(get(j,h,i)for h in range(3)if h!=d)for i in range(40)] for j in range(3)]
                        hidden=[[get(j,d,i)for i in range(40)]for j in range(3)]
                        progs.append(fmean(choose(x,y)for x,y in zip(zip(*visible),zip(*hidden))))
                        base.append(choose(list(map(fmean,visible)),list(map(fmean,hidden))))
                    want=dict(set=best,fixed=fixed,gain=best-fixed,blind=blind,held_set=fmean(progs),
                              held_fixed=fmean(base),held_gain=fmean(progs)-fmean(base))
                    for key,target in want.items():near(target,scores[task][key])
                for key in want:near(scores['all'][key],fmean(scores[f][key]for f in ['tsp','cvrp']))
            plain=view['-100']['all']
            print(seed,a,mode,name,' '.join('%s=%+.4f'%(k,plain[k])for k in ('set','gain','held_gain','blind')),flush=True)
def verify_zip():
    with tempfile.TemporaryDirectory(dir=TMP) as temp,zipfile.ZipFile(ZIP)as archive:
        assert archive.testzip() is None
        assert len(set(archive.namelist()))==len(archive.namelist())
        assert archive.read('verify_tables.py')==(ROOT/'verify_tables.py').read_bytes()
        for info in archive.infolist():
            name=info.filename;p=Path(name)
            assert not p.is_absolute() and '..' not in p.parts
            assert p.suffix in ['.md','.json','.csv'] or name=='verify_tables.py'
            buf=archive.read(name)
            assert b'/Users/' not in buf and b'Authorization: Bearer'not in buf and b'PRIVATE KEY-----' not in buf
            assert not re.search(rb'sk-[A-Za-z0-9]{22,}',buf)
            if name=='verify_tables.py' or p.suffix in ['.json','.csv']:
                (Path(temp)/p).parent.mkdir(parents=True,exist_ok=True)
                (Path(temp)/p).write_bytes(buf)
        subprocess.run([sys.executable,'-IB',str(Path(temp)/'verify_tables.py')],cwd=temp,check=True)
        print(ZIP.name,len(archive.namelist()),'members',hashlib.sha256(ZIP.read_bytes()).hexdigest())
def pdf(n):
    # Render to a staging path. Never replace a verified earlier PDF with a partial build.
    assert n in (1,2,3)and PDF_HOST.is_file()
    with tempfile.TemporaryDirectory(dir=TMP) as td:
        temp=Path(td)/'checked.pdf'
        code="""import sys,os
from pathlib import Path
from pypdf import PdfReader
import routing_report as r
import milestone as m
dest=Path(sys.argv[1]);n=int(sys.argv[2])
m.DEST=r.DEST=dest
if n==3:r.make()
else:m.main(n)
p=PdfReader(dest)
assert len(p.pages)=={1:5,2:7,3:13}[n]
text=[o.extract_text()for o in p.pages]
assert len(set(text))==len(text)
assert all('SKILL-S' in z and len(z)>100 for z in text)
assert 'SkillOpt' in text[0] and 'Skill-S' in text[0] and '189' in text[0] and 'Gain' in text[0]
assert all(bad not in ' '.join(text)for bad in ['\\ufffd','/Users/','NaN','nan%','Infinity'])
"""
        subprocess.run([str(PDF_HOST),'-B','-c',code,str(temp),str(n)],cwd=ROOT,check=True)
        cmd=shutil.which('pdftoppm') or '/opt/homebrew/bin/pdftoppm'
        if Path(cmd).is_file():
            subprocess.run([cmd,'-scale-to','500','-gray',str(temp),str(Path(td)/'preview')],check=True)
            imgs=list(Path(td).glob('preview-*.pgm'));assert len(imgs)=={1:5,2:7,3:13}[n]
            for pg in imgs:
                raw=pg.read_bytes().split(b'\n',3)[-1]
                assert sum(x<220 for x in raw)>.01*len(raw)
        assert temp.stat().st_size>10000
        assert shutil.disk_usage(OUT).free>40.25*2**30
        PDF.parent.mkdir(parents=True,exist_ok=True)
        temp.replace(PDF)
        print(PDF.name,n,'full seed pairs',hashlib.sha256(PDF.read_bytes()).hexdigest(),flush=True)
def main(n):
    assert n in (1,2,3)
    assert __debug__ and shutil.disk_usage(ROOT).free>40.25*2**30
    if n<3 and (ROOT/'analysis/contrasts.csv').exists():
        return
    if n<3 and (ROOT/f'runs/{91801+n}/simple/audit.json').is_file() and (ROOT/f'runs/{91801+n}/detailed/audit.json').is_file():
        return
    flag=ROOT/f'.published-{n}'
    if n<3 and flag.is_file() and PDF.exists() and flag.read_text()==hashlib.sha256(PDF.read_bytes()).hexdigest():return
    TMP.mkdir(exist_ok=True,parents=True)
    for i in range(1,n+1):
        for a in ('simple','detailed'):verify_for_report(i+91800,a)
    if n==3:verify_zip()
    pdf(n)
    flag.write_text(hashlib.sha256(PDF.read_bytes()).hexdigest())
if __name__=='__main__':main(int(sys.argv[1]))

