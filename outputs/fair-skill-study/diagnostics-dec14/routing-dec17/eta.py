"""Only count remaining work, with no cut based on scores or candidate quality."""
from pathlib import Path
import json,time,sqlite3,sys,math
root=Path(__file__).resolve().parent
def estimate(since,seed=91801,n=189):
    now=time.time();sec=now-since;progress=0;rate=0;raw=0;observed=0;operators=0
    for a in ['simple','detailed']:
        cell=root/'runs'/str(seed)/a
        if not (cell/'records.db').exists():continue
        with sqlite3.connect('file:'+str(cell/'records.db')+'?mode=ro',uri=True,timeout=20)as d:
            for kind,stage,pc,all_ in d.execute("select kind,arm,sum(at>=?),count(*)from api group by 1,2",(since,)):
                if kind=='operator':
                    operators+=pc;continue
                if stage in ('set/train','opt/train','common/train','test/readout'):
                    progress+=all_
                    rate+=pc
                    if stage=='common/train':progress+=all_
            for slot in range(3):
                native=cell/'opt'/str(slot)/'native'
                hp=native/'history.json'
                fast=len(json.loads(hp.read_text()))if hp.exists()else 0
                extra=len(list((native/'slow_update').glob('epoch_*/slow_result.json')))
                if fast>0:
                    observed+=fast+max(0,extra-1)
                    raw+=max(0,len(list((native.parent/'members').glob('*.json')))-1)
    target=4*(n*40+9*40)
    print('Since',time.strftime('%H:%M:%S',time.localtime(since)),f'{sec/60:.1f} min, {rate} drafts plus {operators} writer calls. Native {raw} new implementations / {observed} steps.')
    if rate>0 and sec>0:
        per=60*rate/sec
        print(f'Observed {per:.1f} drafts/min; {progress} draft equivalents incl. shared start. Unused cache adjustment {40*(observed-raw)}. Max remaining {target-progress}. Linear estimate {(target-progress)/(60*per):.2f} h, assumes no new skips and unchanged pace.')
if __name__=='__main__':
    since=time.time()-60*float(sys.argv[1]) if len(sys.argv)>1 else time.mktime(time.strptime('2026-12-17 03:51:02','%Y-%m-%d %H:%M:%S'))
    estimate(since,*map(int,sys.argv[2:]))
