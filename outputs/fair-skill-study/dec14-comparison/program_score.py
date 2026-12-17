"""Post-choice comparison. Read only from committed validation decisions and existing test panels."""
from summarize import scores,done
from common import *

def measure(a,s):
    rec=read(HERE/'program_routes'/a/f'{s}.json')
    assert rec['texts']==digest(bundle(a,s))
    v=scores(a,s)
    results={}
    for pol in ('choices','draws'):
        systems=[rec['choices']]*3 if pol=='choices'else rec['draws']
        stats={}
        margin=[];switches=0;perf={k:[]for k in ('family','local')}
        for i in range(120):
            for k in perf:perf[k].append(fmean(v[p[k][i]][r][i]for r,p in enumerate(systems)))
            if any(p['family'][i]!=p['local'][i]for p in systems):
                switches+=1
                margin.append(perf['local'][-1]-perf['family'][-1])
        stats.update(switches=switches,wins=sum(z>1e-9 for z in margin),ties=sum(abs(z)<=1e-9 for z in margin),
                      losses=sum(z< -1e-9 for z in margin),change=sum(margin)/120)
        for k,y in perf.items():
            stats[k]=fmean(y)
            for j,f in enumerate(env.FAMILIES):stats[k+'_'+f]=fmean(y[j*40:j*40+40])
        assert abs(stats['change']-stats['local']+stats['family'])<1e-8
        results[pol]=stats
    return results

def aggregate(arms,seeds):
    result={}
    for a in arms:
        full={str(s):measure(a,s)for s in seeds}
        agg={}
        for k in ('choices','draws'):
            rows=[z[k]for z in full.values()]
            agg[k]={m:(sum if m in ('switches','wins','ties','losses')else fmean)(r[m] for r in rows)for m in rows[0]}
        result[a]=dict(averages=agg,by_seed=full)
    return result
if __name__=='__main__':
    now=done()
    data=aggregate(ARMS if now else ARMS[:2],now or SEEDS)
    for a,r in data.items():
        for k,d in r['averages'].items():
            print(a,k,{key:round(x,4) for key,x in d.items()if '_' not in key})
    if len(now)==6:write(HERE/'program_scores.json',data)

