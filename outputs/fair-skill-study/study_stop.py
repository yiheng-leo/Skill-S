"""One-off limit for the five runs already launched on this Mac. No recurring job."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import fcntl,json,os,signal,shutil,subprocess,time
root=Path(__file__).resolve().parent
res=root/'wiki-study'/'resources'
zone=timezone(timedelta(hours=8))
until=datetime(2026,12,13,6,30,tzinfo=zone).timestamp()
expected={58371:('22:48:30','wiki_compare.py run'),63287:('23:03:24','paired_compare.py'),
          70440:('23:15:10','neutral_run.py run'),79803:('23:34:31','free_study.py run'),
          88075:('00:01:53','procedure_compare.py')}
def study_groups():
    ps=subprocess.run(['/bin/ps','-p',','.join(map(str,expected)),'-o','pid=,pgid=,lstart=,command='],capture_output=True,text=True)
    if ps.returncode not in (0,1):raise RuntimeError(ps.stderr[:140])
    ok=[]
    for line in ps.stdout.splitlines():
        pid,group,body=line.split(maxsplit=2)
        pid=int(pid)
        if pid in expected and str(pid)==group:
            start,script=expected[pid]
            if start+' 2026' in body and body.rstrip().endswith(script) and 'Python' in body:ok.append(pid)
    return ok
def state(reason,groups):
    return dict(asof=datetime.now(zone).isoformat(timespec='seconds'),deadline='2026-12-13 06:30:00 HKT',
                minimum_available_gib=40,available_gib=round(shutil.disk_usage(root).free/2**30,3),state=reason,groups=groups)
def note(reason,groups):
    row=state(reason,groups)
    tmp=res/'cutoff.tmp';tmp.write_text(json.dumps(row));tmp.replace(res/'cutoff.json')
    print(row,flush=True)
def main():
    held={}
    with (res/'cutoff.lock').open('a') as guard:
        fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        note('watching',study_groups())
        last=time.monotonic()
        while not (res/'finished').exists():
            seconds=until-time.time()
            free=shutil.disk_usage(root).free/2**30
            if free<=40 or seconds<=120:
                for name in ['network-0','network-1','network-2','network-3']+(['cpu'] if seconds<=35 or free<=40 else []):
                    if name in held:continue
                    f=(root/'locks'/name).open('a')
                    try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    except BlockingIOError:f.close()
                    else:held[name]=f
            if free<=40 or seconds<=25:
                reason='storage' if free<=40 else 'deadline'
                active=study_groups()
                note(reason,active)
                # Only the verified leaders' dedicated process groups. Never a user shell.
                for pid in active:
                    if pid in study_groups():
                        try:os.killpg(pid,signal.SIGTERM)
                        except ProcessLookupError:pass
                (res/'finished').touch()
                return
            if time.monotonic()-last>=300:
                note('watching',study_groups());last=time.monotonic()
            time.sleep(3 if seconds>125 else .2)
        note('finished',study_groups())
if __name__=='__main__':main()
