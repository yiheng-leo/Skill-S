"""Read-only progress and bottleneck monitor. No model requests and no raw text."""
from pathlib import Path
import time,sqlite3,fcntl,json,shutil,collections,datetime,sys
ROOT=Path(__file__).resolve().parent
def count_lanes(which,n):
    used=0
    for j in range(n):
        try:
            with (ROOT/'locks'/(which+str(j))).open('rb') as f:
                try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:used+=1
        except FileNotFoundError:continue
    return used
def report(lag=300):
    now=time.time()
    by=collections.Counter();fail=collections.Counter()
    for p in sorted(ROOT.glob('runs/*/*/records.db')):
        with sqlite3.connect('file:'+str(p)+'?mode=ro',uri=True,timeout=10)as d:
            row=d.execute("select count(*),sum(at>=?),sum(at>=?),sum(ip+op),sum(at>=? and kind='operator'),max(at) from api",(now-lag,now-60,now-lag)).fetchone()
            jobs=d.execute('select count(*) from roll').fetchone()[0]
            info=d.execute("select arm,count(*),sum(ip+op)from api group by arm").fetchall()
        if row[0]==0:continue
        by.update(calls=row[0],recent=row[1],minute=row[2],tokens=row[3],writers=row[4],jobs=jobs)
        notices=p.parent/'provider_events.jsonl'
        if notices.exists():
            with notices.open() as file:
                for ln in file:
                    try:
                        x=json.loads(ln)
                        if datetime.datetime.fromisoformat(x['at']).timestamp()>now-lag:
                            fail[str(x.get('http',x['event']))]+=1
                    except (KeyError,ValueError):pass
        if len(sys.argv)>1:print(p.parent.name,p.parent.parent.name,int(now-row[-1]),'s',','.join(f'{a.split("/")[0]} {n}/{t/1e6:.2f}M'for a,n,t in info))
    print(time.strftime('%H:%M:%S'),dict(by),'recent events',dict(fail),'rate',round(by['recent']*60/lag,1),'req/min')
    health=json.loads((ROOT/'health.json').read_text())
    caps=json.loads((ROOT/'limits.json').read_text())
    caps['cpu']=caps.pop('spare_ceiling',3)
    print('active',*[f'{k} {count_lanes(k,v)}/{v}'for k,v in caps.items()],f'CPU idle {health["idle"]:.0f}% memory {health["mem_pct"]}% free {shutil.disk_usage(ROOT).free/2**30:.2f} GiB', 'paused' if health['paused']else '')
if __name__=='__main__':report()
