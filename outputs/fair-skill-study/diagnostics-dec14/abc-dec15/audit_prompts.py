"""Secondary context audit. Checks strings only, never judges model understanding."""
import core as c, candidates
from core import read,env,OLD
from pathlib import Path
import re,csv
from collections import Counter,defaultdict
def scan():
    rows=[]
    for s in c.SEEDS:
        for method in ['set','opt']:
            where=c.base(s)
            origin=OLD if s in c.OLD_SEEDS else where
            if method=='set':
                group=candidates.data(s,'set')['members'][:18]
                paths=[]
                for v in group[1:]:
                    folder,tag=v.get('request',('.',candidates.ordinary(s).key+'/'+v['proposal_tag']))
                    paths.append(OLD/folder/'requests'/(tag+'.json'))
                assert len(paths)==17
                tags=[z for m in group for z in m['cache_tags']]
            else:
                paths=sorted((origin/'requests'/'ops'/'d14-simple-opt-3-36'/str(s)).rglob('*.json'))
                tags=sorted({r['proposed_tag']for j in range(3)for r in read(c.optpath(s,36,j)/'history.json')if r['proposed_tag']})
                assert paths
            exact=Counter()
            for path in paths:
                raw='\n'.join(v['content']for v in read(path)['request']['messages'])
                exact['all_interfaces']+=all(z in raw for z in env.evaluation.TASKS.values())
                exact['contract']+=env.evaluation.CONTRACT in raw
                exact['online_line']+='Future items are unknown.'in raw
                exact['feasibility_line']+='unvisited contains only capacity-feasible customers.'in raw
                exact['one_or_more_signatures']+=('select_next_node('in raw or 'score(item, bins)'in raw)
            checks=0
            for tag in tags:
                origin=c.cached(s,tag).parents[4]
                for f in c.inner.F:
                    for n in (1,2):
                        path=origin/'requests'/tag/'inner'/f/(str(n)+'.json')
                        msg=read(path)['request']['messages'][-1]['content']
                        assert msg.startswith(env.evaluation.TASKS[f]+'\n'+env.evaluation.CONTRACT)
                        checks+=1
            rows.append(dict(seed=s,method=method,writer_calls=len(paths),**exact,verified_coding_calls=checks))
    return rows
if __name__=='__main__':
    rows=scan()
    with open(c.HERE/'tables/writer_context.csv','w',newline='')as out:
        w=csv.DictWriter(out,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    for m in ('set','opt'):
        print(m,{k:sum(z[k]for z in rows if z['method']==m)for k in list(rows[0])[2:]})

