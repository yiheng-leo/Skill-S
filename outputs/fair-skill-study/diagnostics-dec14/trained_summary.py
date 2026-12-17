"""Check H1–H20 traces for Skill-S after learning. No imports from the model runner."""
from statistics import fmean as mean, mean as exact
from pathlib import Path
from collections import defaultdict
import json, math
D=Path(__file__).resolve().parent
T=D/'trained20'
fam=['tsp','cvrp','bp']
def read(p):return json.loads(p.read_text())
def choose(seq):return max(range(len(seq)),key=lambda i:(-seq[i]['design'].count(-100),exact(seq[i]['design'])))
def data():
    order=read(T/'plan.json')['tags']
    rows={}
    for s,tags in order.items():
        assert len(tags)==9 and len(set(tags))==9
        saved=read(T/('replay-'+s+'.json'))
        assert [r['tag'] for r in saved]==tags
        for j,(tag,o) in enumerate(zip(tags,saved)):
            for g,f in enumerate(fam):
                traj=read(D/'learned'/tag/(f+'.json'))+read(T/tag/(f+'.json'))
                assert len(traj)==len(o['raw'])==20
                q=[]
                for i,t in enumerate(traj):
                    b=choose(traj[:i+1])
                    assert o['kept'][f][i]==b+1
                    a=t['design']
                    assert len(a)==28 and a.count(-100)==o['failed'][f][i] and t['iteration']==i+1
                    a1=traj[b]['design']
                    v=o['raw'][i][40*g:40*g+40]
                    v1=o['raw'][b][40*g:40*g+40]if a1.count(-100)<28 else [-100.]*40
                    assert len(v)==len(v1)==40
                    q.append(dict(design=mean(a),fresh=mean(v),design_kept=mean(a1),fresh_kept=mean(v1),
                      fails=a.count(-100),fresh_fails=v.count(-100),kept_fails=a1.count(-100),best=b+1))
                rows[(s,j//3,f,j%3)]=q
    assert len(rows)==81
    for s,entries in read(T/'result.json').items():
        for h,entry in entries.items():
            for ky,k in [('raw','fresh'),('kept','fresh_kept')]:
                m=mean(z[int(h)-1][k]for l,z in rows.items()if l[0]==s)
                assert abs(m-entry[ky]['single_draw'])<=1.e-7,(s,h,m,entry[ky]['single_draw'])
    return rows
def seq(rows,k):return [mean(v[k] for v in step)for step in zip(*rows.values())]
def compare(rows,k,n=2):
    a=seq(rows,k)
    delta=[v[-1][k]-v[n-1][k] for v in rows.values()]
    return [len(rows),*[round(t,3)for t in [a[n-1],a[-1],mean(a[:5]),mean(a[-5:])]],sum(x>1.e-8 for x in delta),sum(abs(x)<=1.e-8 for x in delta),sum(x< -1.e-8 for x in delta)]
def show(rows):
    for name,sub in [('all',rows)]+[(s,{l:z for l,z in rows.items() if s in l})for s in ['91501','91502','91503',*fam]]:
        for k in ['design','fresh','design_kept','fresh_kept']:
            print(name,k,compare(sub,k))
    for k in ('design','fresh'):
        e='fails' if k=='design' else 'fresh_fails'
        ok={l:r for l,r in rows.items()if not any(z[e]for z in r)}
        both={l:r for l,r in rows.items()if r[1][e]+r[-1][e]==0}
        print(k,'no failures over 20',compare(ok,k) if ok else None)
        print(k,'valid at H2 and H20',compare(both,k)if both else None)
        print(k,'H10 instead of H2',compare(rows,k,10))
        print(k,'errors at step', [sum(z[e]>0 for z in v)for v in zip(*rows.values())])
    for k in ['design','design_kept','fresh','fresh_kept']:
        print(k, [round(t,3)for t in seq(rows,k)])
    r=read(T/'result.json')
    for h in [1,2,5,10,20]:
        vals=[z[str(h)]['kept']['set']for z in r.values()]
        print(h,'retained set',round(mean(vals),3),[round(v,3)for v in vals])
if __name__=='__main__':show(data())
