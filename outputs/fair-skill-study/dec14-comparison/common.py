"""Shared runner. The reference checkouts contain data only. No credential material is copied."""
import json,sys,os,time,threading,shutil,re,random,subprocess,hashlib,fcntl
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from statistics import fmean
for k in ('OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
HERE=Path(os.environ.get('SKILL_S_RESULTS',Path(__file__).resolve().parent))
ROOT=HERE.parent
BASE=ROOT/'lace-rounds-v1'
REF=Path(os.environ.get('SKILL_S_REFERENCES',Path(__file__).resolve().parents[3]/'references'))
sys.path.insert(0,str(ROOT))
import fair_shared as env
from assess import read,write,digest
from cityu import Gateway
from backend import _lock_file
SEEDS=(701,702,703,801,802,803)
ARMS=('joint','native','trace','evo')
NS='dec14-comparison'
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def lock(path,item):
    if path.is_file():
        if read(path)!=item:raise ValueError(f'Changed locked file: {path}')
    else:write(path,item)
def health():
    if (HERE/'STOP').exists() or shutil.disk_usage(ROOT).free<40.2*(2**30):raise RuntimeError('Paused: disk or stop file')
    if time.monotonic()-health.last<30:return
    with health.mutex:
        while time.monotonic()-health.last>=30:
            stats={'at':time.time(),'storage_GiB':round(shutil.disk_usage(ROOT).free/2**30,2),'load':os.getloadavg()[0]}
            if sys.platform=='darwin':
                a=subprocess.run(['iostat','-c','2','-w','1'],capture_output=True,text=True,timeout=8)
                if not a.returncode:stats['idle']=float(a.stdout.splitlines()[-1].split()[-4])
                b=subprocess.run(['memory_pressure','-Q'],capture_output=True,text=True,timeout=6)
                if not b.returncode:stats['free_mem_pct']=int(re.search(r'percentage:\s*(\d+)%',b.stdout).group(1))
            write(HERE/'health.json',stats)
            if stats['storage_GiB']<40.2 or (HERE/'STOP').exists():raise RuntimeError('Paused: free storage/STOP')
            if stats.get('idle',100)>=22 and stats.get('free_mem_pct',100)>=18 and stats['load']<=max(6,os.cpu_count()*1.4):
                health.last=time.monotonic()
                return
            print('Cooling',stats,flush=True);time.sleep(25)
health.last=-1e4;health.mutex=threading.Lock()
def network():
    health()
    env._GW=Gateway(ROOT)
    return env._GW
def bundle(arm,s):
    if arm in ('joint','native'):return read(BASE/'frozen.json')['teams'][str(s)]['texts'][arm]
    return read(HERE/'trained'/arm/f'{s}.json')['texts']
def mapping(arm,s):
    texts=bundle(arm,s)
    return [[f'lace-rounds-v1-test/{s}/{j}/{n}/{digest(z)[:24]}' for n in [1,2,3]]for j,z in enumerate(texts)]
def call(kind,path,prompt,system,seed,temperature,max_tokens,phase='train'):
    health()
    assert max_tokens<=8192 and len(prompt)<120000
    tag=f'{NS}/{path}'
    payload=dict(model=env.MODEL,messages=[dict(role='system',content=system),dict(role='user',content=prompt)],
                 seed=seed,user='fair-study-'+str(seed),temperature=temperature,max_tokens=max_tokens)
    target=ROOT/'calls'/(tag+'.json')
    with env.network_slot():
        v=env.gateway().request(payload,target,kind,NS+'/'+phase)
    return (v['choices'][0]['message'].get('content') or '').strip()
def seedof(x):return int(env.digest(x)[:7],16)
def readonly_check():
    assert read(BASE/'training-inputs.json')==env.CASES
    assert len(read(BASE/'instances.json')['cases'])==120
    assert list(read(BASE/'frozen.json')['teams'])==list(map(str,SEEDS))
    assert env.MODEL=='CS/DeepSeek-V4-Flash-FP8'
    for s in SEEDS:
        for a in ('joint','native'):
            assert read(BASE/'frozen.json')['teams'][str(s)]['tags'][a]==mapping(a,s)

