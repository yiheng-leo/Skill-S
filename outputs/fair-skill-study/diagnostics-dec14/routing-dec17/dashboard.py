"""Check services and the remaining *work* without examining held-out results."""
from pathlib import Path
import time,sqlite3,json,math,sys,collections
from statistics import fmean
root=Path(__file__).resolve().parent
def query(seed,mode):
    cell=root/'runs'/str(seed)/mode
    if not (cell/'records.db').exists():return
    with sqlite3.connect('file:'+str(cell/'records.db')+'?mode=ro',uri=True,timeout=25)as d:
        r=d.execute("select arm, kind,count(*),sum(ip+op),sum(at>=?),round(?-max(at))from api group by 1,2",(time.time()-300,time.time())).fetchall()
        sts=[f'{a.split("/")[0]}-{k[0]}:{n} @ {t/1e6:.2f}M ({lag:.0f}s)' for a,k,n,t,n5,lag in r if n>0 and 'train'in a]
        stages=d.execute("select substr(path,9,1),substr(path,11,instr(substr(path,11,20),'/')-1),count(*),sum(ip+op) from api where path like 'ops/opt/%'group by 1,2").fetchall()
        roll=d.execute("select count(*)from roll where tag like 'impl/train/%'").fetchone()[0]
        paid=d.execute("select sum(ip+op),count(*)from api where arm like 'opt/%'and kind='heuristic'").fetchone()
    if not r:return
    gen=len(list((cell/'set').glob('g???.json')))-1
    chains=[];complete=[]
    for slot in range(3):
        native=cell/'opt'/str(slot)/'native'
        hp=native/'history.json'
        n=len(json.loads(hp.read_text()))if hp.exists()else 0
        k=sum(int(v.parent.name.split('_')[1])>=2 for v in (native/'slow_update').glob('epoch_*/slow_result.json'))
        chains.append((n,k))
        for s,stage,c,t in stages:
            if slot!=int(s):continue
            if stage.startswith(('fast-','slow-')):
                kind,j=stage.split('-')
                if (kind=='fast' and int(j)<=n) or(kind=='slow'and int(j)<=k+1):complete.append((kind,c,t))
    print(seed,mode,f'Gen {gen}, {chains}  rolls {roll}  {sum(j[4]for j in r)} recent')
    print('  '+' '.join(sts))
    print('  Native M projected at full use, excludes shared startup, ignores duplicates, partial updates and later text growth')
    if not paid[1]:return
    totals=[paid[0]/paid[1]*7440]
    for kind,n in [('fast',126),('slow',60)]:
        v=[t for k,c,t in complete if k==kind]
        totals.append(fmean(v)*n if v else 0)
    print('  ',[round(n/1e6,2)for n in totals],round(sum(totals)/1e6,2),'M total (0 = pending sample)')
if __name__=='__main__':
    for seed in (91801,91802,91803):
        if len(sys.argv)>1 and seed!=int(sys.argv[1]):continue
        for mode in ('simple','detailed'):query(seed,mode)
