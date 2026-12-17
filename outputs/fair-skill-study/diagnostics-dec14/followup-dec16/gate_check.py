"""Audit the native SkillOpt decision rule from saved code and 36 selection outcomes.
A slow-update console message labels the candidate hard rate next to the current
soft score. Check the decisions and native JSON, without parsing console text.
"""
import os,sys
for key in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS'):os.environ[key]='1'
from statistics import fmean
from pathlib import Path
import trial as t,context_check as ctx,scoring
from trial import read,home,c,HERE

def check_arm(arm,partial=False):
    assert arm in ('informed','native')
    resolve=t.record if arm=='informed' else ctx.lookup
    hist=[]
    def identical(x,y):assert abs(float(x)-float(y))<1e-9,(x,y)
    for seed in t.CONF:
        base=(home(seed)if arm=='informed'else ctx.root(seed))/arm
        for chain in range(3):
            folder=base/str(chain); env=folder/'native'
            if partial and not (folder/'final.json').exists():continue
            p=read(folder/'protocol.json')
            assert p['revision']==c.opt.pinned.REVISION and p['epochs']==4
            a=read(folder/'history.json');steps=read(env/'history.json')
            assert len(a)==12 and len(steps)==8 and a[0]['skill']==c.S0
            prev=a[0];assert prev['selection']==read(resolve(seed,prev['tag']))['selection']
            for v in a[1:]:
                stage=v['stage'];phase,index=stage.split('-');n=int(index)
                assert phase in ('fast','slow')
                if phase=='fast':
                    entry=steps[n-1]
                    assert entry.get('gate_metric','soft')=='soft'
                else:entry=read(env/'slow_update'/f'epoch_{n:02d}'/'slow_result.json')
                assert entry.get('action','skip')==v['action']
                accept=v['action'].startswith('accept')
                baseline=fmean(prev['selection'])
                value=soft=hard=delta=''
                if v['proposed_tag']:
                    ob=read(resolve(seed,v['proposed_tag']))
                    assert len(ob['selection'])==36
                    value=fmean(ob['selection']);delta=value-baseline
                    soft=(100+value)/10000
                    hard=fmean(x>0 for x in ob['selection'])
                    identical(entry['selection_soft'],soft);identical(entry['selection_hard'],hard)
                    if abs(delta)>1e-7:assert accept==(delta>0),(seed,chain,stage,delta,v['action'])
                    if accept:assert ob['selection']==v['selection'] and ob['skill']==v['skill']
                else:assert not accept
                if not accept:
                    assert prev['selection']==v['selection'] and prev['skill']==v['skill']
                prev=v
                if phase=='fast'and 'current_score'in entry:
                    identical((fmean(v['selection'])+100)/10000,entry['current_score'])
                hist.append(dict(method=arm,seed=seed,chain=chain+1,stage=stage,prior=baseline,candidate=value,
                                 hard=hard,soft=soft,change=delta,action=v['action'],accepted=int(accept),
                                 retained=fmean(v['selection']),reused=int(v['reused'])))
            assert prev['skill']==read(folder/'final.json')['skill']
    if not partial:
        assert len(hist)==6*3*11
        scoring.out('gate_'+arm,hist)
    print(arm,len(hist),'updates',sum(r['accepted']for r in hist),'accepted',sum(r['change']==''for r in hist),'skipped',sum(r['reused']for r in hist),'reused')
if __name__=='__main__':check_arm(sys.argv[1],'--partial'in sys.argv)
