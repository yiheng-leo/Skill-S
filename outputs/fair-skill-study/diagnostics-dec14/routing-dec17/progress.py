"""Read-only progress check. No model calls, no access to raw credentials."""
from pathlib import Path
import sys,sqlite3,time,datetime,json,shutil,collections
ROOT=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text())
def snap():
    now=time.time();entries=[]
    for p in sorted(ROOT.glob('runs/*/*/records.db')):
        folder=p.parent
        seed=int(folder.parent.name)
        with sqlite3.connect('file:'+str(p)+'?mode=ro',uri=True,timeout=20)as d:
            by=d.execute('select arm,kind,count(*),sum(ip+op),max(at),sum(at>=?) from api group by arm,kind',(now-300,)).fetchall()
            draws=d.execute("select substr(tag,6,5), count(*)from roll group by 1").fetchall()
        shared=sum(i[2] for i in by if i[0].startswith('common'))
        def n(label):
            return sum(i[2]for i in by if i[0].startswith(label)and i[1]=='heuristic')
        grace=round(now-max([i[4]for i in by]+[0]))
        logs={p.stem:p.read_text(errors='replace').splitlines()[-1][:160]for p in folder.glob('*.log')if p.stat().st_size>0}
        steps=[]
        for j in range(3):
            a=folder/'opt'/str(j)/'native'
            steps.append(len(read(a/'history.json'))if (a/'history.json').exists()else 0)
        notices=folder/'provider_events.jsonl'
        errors=collections.Counter(json.loads(l).get('event','?') for l in notices.read_text().splitlines())if notices.exists()else {}
        entry=dict(key=str(seed)+'/'+folder.name,seconds=grace,last5min=sum(i[-1] for i in by),calls=sum(i[2]for i in by),
             trainroll=dict(draws).get('train',0),testroll=dict(draws).get('reado',0),
             tokens=sum(i[3]for i in by),starter=shared,skilldrafts=n('set'),optdrafts=n('opt'),setgenerations=len(list((folder/'set').glob('g*.json')))-1,
             native=steps,logs=logs,events=dict(errors))
        entries.append(entry)
    return entries
if __name__=='__main__':
    e=snap();print(time.ctime(),read(ROOT/'health.json'),round(shutil.disk_usage(ROOT).free/2**30,2))
    print('seed/start   gen   fast steps per chain   shared/set/opt drafts   rolls   total    last5min   tokens   silent(s)   events')
    for i in e:
        print(i['key'],i['setgenerations'],i['native'],[i[k]for k in ('starter','skilldrafts','optdrafts')],i['trainroll'],i['calls'],i['last5min'],i['tokens'],i['seconds'],i['events'])
        for k,v in i['logs'].items():
            if '--logs'in sys.argv or any(m in v for m in ['Exception','Failure','Error','Assertion','Traceback']):print(k,v)
    print('aggregate',sum(i['calls']for i in e),'calls,',sum(i['last5min']for i in e),'last 5 min,',sum(i['tokens']for i in e),'tokens')

