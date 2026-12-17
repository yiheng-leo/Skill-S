"""Lightweight macOS/Linux backpressure for this experiment. No process signaling or file deletion."""
from pathlib import Path
import os,time,fcntl,shutil,json,subprocess,re,sys
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'wiki-study'/'resources'
LOCKS=ROOT/'locks'
def sample():
    if sys.platform.startswith('linux'):
        def cpu_times():
            fields = [int(v) for v in Path('/proc/stat').read_text().splitlines()[0].split()[1:9]]
            return fields[3], sum(fields)
        a, before = cpu_times()
        time.sleep(1)
        b, after = cpu_times()
        mem = {line.split(':')[0]: int(line.split()[1])
               for line in Path('/proc/meminfo').read_text().splitlines()
               if line.startswith(('MemTotal:', 'MemAvailable:'))}
        return dict(at=time.strftime('%Y-%m-%d %H:%M:%S'),
                    idle=100 * (b-a) / max(1, after-before),
                    mem_pct=100 * mem['MemAvailable'] / mem['MemTotal'],
                    free_GiB=round(shutil.disk_usage(ROOT).free/2**30,2),load1=os.getloadavg()[0])
    # Last second, percent CPU idle precedes the final three load-average columns.
    s=subprocess.check_output(['iostat','-c','2','-w','1'],text=True,timeout=6)
    idle=float(s.splitlines()[-1].split()[-4])
    assert 0<=idle<=100
    m=subprocess.check_output(['memory_pressure','-Q'],text=True,timeout=4)
    avail=int(re.search(r'percentage:\s*(\d+)%',m).group(1))
    return dict(at=time.strftime('%Y-%m-%d %H:%M:%S'),idle=idle,mem_pct=avail,
                free_GiB=round(shutil.disk_usage(ROOT).free/2**30,2),load1=os.getloadavg()[0])
def main():
    OUT.mkdir(exist_ok=True)
    unique=(OUT/'monitor.lock').open('a')
    fcntl.flock(unique,fcntl.LOCK_EX|fcntl.LOCK_NB)
    n=hot=cool=0;why='';held={};t0=time.monotonic();last=0
    # Guard only our locks. Existing workers release after their current task.
    # Never occupy the CPU while waiting for an in-flight model call to return.
    while not (OUT/'finished').exists():
        try:
            row=sample()
            n+=1
            if n==1 or n%30==0:
                total=int(subprocess.check_output(['du','-sk',str(ROOT)],text=True,timeout=30).split()[0])
            row['study_MiB']=round(total/1024,1)
            hot=hot+1 if row['idle']<15 else 0
            reason='storage' if row['free_GiB']<=40 or total>2*1024**2 else 'memory' if row['mem_pct']<=12 else 'cpu' if hot>=2 else ''
            cool=cool+1 if row['idle']>=25 and row['mem_pct']>=18 and not reason else 0
            before=why
            if reason:why=reason
            elif cool>=2:why=''
            if why:
                for name in ['cpu','network-0','network-1','network-2','network-3']:
                    if name not in held:
                        f=(LOCKS/name).open('a')
                        try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                        except BlockingIOError:f.close()
                        else:held[name]=f
            elif held:
                for f in held.values():f.close()
                held={}
            row.update(paused_for=why,waiting_locks=len(held))
            tmp=OUT/'latest.tmp'
            tmp.write_text(json.dumps(row));tmp.replace(OUT/'latest.json')
            if before!=why or time.monotonic()-last>300 or n==1:
                print(json.dumps(row),flush=True);last=time.monotonic()
        except Exception as e:print(type(e).__name__,str(e)[:150],flush=True)
        if '--once' in sys.argv:return
        time.sleep(18)
if __name__=='__main__':main()
