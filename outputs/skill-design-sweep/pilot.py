"""Reproducible, three-family pilot. Run: python3 pilot.py inner|outer."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import math
import statistics as st
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / 'work/smoke_compare'))
from cityu import Gateway, MODEL, strip_fence
from skill_s.benchmarks import tsp, cvrp, bin_packing

FAMILIES = ('tsp', 'cvrp', 'bp')
SKILLS = {
    'local': 'Prefer a smaller immediate cost when other features are equal. Use future risk to break close decisions.',
    'future': 'Prefer a smaller future risk when other features are equal. Use immediate cost to break close decisions.'
}
DETAILS = {
    'local': 'Workflow: rank feasible actions by immediate cost, then inspect near ties. Knowledge: similar immediate costs can hide different follow-up burdens. Failure check: verify increasing immediate cost alone never improves the ranking and the rule is sensitive to it.',
    'future': 'Workflow: rank feasible actions by future risk, then inspect near ties. Knowledge: an attractive current move can leave an expensive follow-up. Failure check: verify increasing future risk alone never improves the ranking and the rule is sensitive to it.'
}
TASK = """Design three constructive heuristic scoring rules guided by the ONE supplied skill. Each minimizes a weighted sum. Reply only with JSON object {"tsp":[...],"cvrp":[...],"bp":[...]}, each with 5 finite numeric weights (signed allowed, absolute value <= 100). Terms in order: immediate cost x, future risk y, context z, x*y, y*z. Values roughly 0..1. For TSP: x=distance to next city, y=distance to its nearest remaining successor (or depot at end), z=distance from candidate to depot; distances divided by sqrt(2). CVRP: x=travel cost same scaling, y=nearest capacity-feasible onward distance or depot, z=fraction of remaining load consumed. Online bin packing: x=indicator of opening a bin, y=absolute distance of post-placement residual capacity from either zero or mean item size observed through current arrival (minimum of the two distances, normalized by bin capacity), z=post-placement residual fraction. Opening a new bin is always an option. Equal scores select lowest index. Improve normalized performance on the design examples. Continue to respect the skill throughout revisions."""
def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, indent=1))
    tmp.replace(path)

def instances(split):
    result = []
    for idx in range(10 if split=='audit' else 6):
        seed = {'design':10100,'select':20100,'audit':30100}[split]+idx
        result.extend([tsp(18,seed=seed,distribution='uniform' if idx%2==0 else 'clustered'),
                       cvrp(16,seed=seed+200,capacity=18 if idx%2 else 36),
                       bin_packing(45,seed=seed+400,scale=32 if idx%2 else 54)])
    return result

def cost(data, w):
    a,b,c,d,e = w
    def score(x,y,z):
        return a*x+b*y+c*z+d*x*y+e*y*z
    if data['family']=='bp':
        free=[]; seen=0
        for count,q in enumerate(data['items'],1):
            seen+=q; cap=data['capacity']
            options=[]
            for k,room in enumerate([*free,cap]):
                if room>=q:
                    rem=room-q
                    options.append((score(int(k==len(free)),min(rem,abs(rem-seen/count))/cap,rem/cap),k))
            k=min(options)[1]
            if k==len(free): free.append(cap)
            free[k]-=q
        return len(free)
    points=data['coordinates']
    ds=[[math.dist(i,j) for j in points] for i in points]
    cap=data.get('capacity',1);dem=data.get('demands',[0]*len(points))
    room=cap; pos=0; todo=set(range(1,len(points))); total=0
    while todo:
        options=[]
        for k in todo:
            if dem[k]>room: continue
            onward=min((ds[k][j] for j in todo if j!=k and dem[j]<=room-dem[k]),default=ds[k][0])
            z=ds[k][0]/math.sqrt(2) if data['family']=='tsp' else dem[k]/room
            options.append((score(ds[pos][k]/math.sqrt(2),onward/math.sqrt(2),z),k))
        if options:
            k=min(options)[1];todo.remove(k);room-=dem[k]
        else:
            k=0;room=cap
        total+=ds[pos][k]; pos=k
    return total+ds[pos][0]
SETS={s:instances(s) for s in ('design','select','audit')}
REF={s:[cost(i,[1,0,0.00001 if i['family']=='bp' else 0,0,0]) for i in rows] for s,rows in SETS.items()}
def evaluate(w,s):
    return [100*(ref/cost(i,w[i['family']])-1) for i,ref in zip(SETS[s],REF[s])]
def means(v):
    return [round(st.mean(v[i::3]),5) for i in range(3)]
def follows(w,name):
    # Partial derivative of a bilinear score attains extrema at corners.
    a,b,c,d,e=w
    vals=[a+d*y for y in (0,1)] if name=='local' else [b+d*x+e*z for x in (0,1) for z in (0,1)]
    return min(vals)>=-1e-8 and max(vals)>1e-8

def call(tag,prompt,kind='heuristic'):
    seed=int(hashlib.sha256(tag.encode()).hexdigest()[:7],16)
    payload={'model':MODEL,'messages':[{'role':'system','content':'Return only the requested response. Be concise.'},{'role':'user','content':prompt}],
             'temperature':0.7,'max_tokens':1500,'seed':seed,'user':'skill-sweep-'+str(seed)}
    ans=gw.request(payload,ROOT/'calls'/(tag+'.json'),kind,'pilot/train')
    return strip_fence(ans['choices'][0]['message'].get('content') or '')

def trajectory(tag,skill,depth,concept=None):
    out=ROOT/'history'/(tag+'.json')
    rows=json.loads(out.read_text()) if out.exists() else []
    for n in range(len(rows)+1,depth+1):
        valid=[r for r in rows if 'w' in r]
        prev=''
        if valid:
            best=max(valid,key=lambda r: st.mean(r['design']))
            prev='\nDesign feedback (higher is better), family order TSP/CVRP/BP. Incumbent weights and family scores: '+json.dumps([best['w'],means(best['design'])])+'. Last three proposals and their family scores: '+json.dumps([[r['w'],means(r['design'])] for r in valid[-3:]])
        raw=call(tag+'/'+str(n),TASK+'\nSkill: '+skill+prev+'\nAttempt '+str(n)+'.')
        row={'n':n}
        try:
            w=json.loads(raw)
            if set(w)!=set(FAMILIES) or not all(isinstance(v,list) and len(v)==5 and all(type(t) in (int,float) and abs(t)<=100 for t in v) for v in w.values()): raise ValueError()
        except (ValueError,TypeError,AttributeError):
            row['invalid']=True
        else:
            row.update(w=w,**{s:evaluate(w,s) for s in SETS})
            if concept: row['adherence']=[follows(w[f],concept) for f in FAMILIES]
        rows.append(row);dump(out,rows)
    return rows

def text_for(name,form):
    if form=='short':
        return SKILLS[name]
    detail=DETAILS[name] if form=='expanded' else DETAILS[name].split(' Failure check:')[0]
    return SKILLS[name]+' '+detail

def inner(arg):
    name,form,rep=arg
    trajectory(f'inner-{name}-{form}-{rep}',text_for(name,form),20,name)

def best_at(rows,d):
    valid=[r for r in rows[:d] if 'w' in r]
    return max(valid,key=lambda r:st.mean(r['design']))

def envelope(pool,key):
    return [max(scores) for scores in zip(*(p[key] for p in pool))]

def outer(rep):
    pool=[]
    for name in SKILLS:
        tag=f'inner-{name}-expanded-{rep}'
        r=best_at(json.loads((ROOT/'history'/(tag+'.json')).read_text()),3)
        pool.append(dict(id=name,skill=text_for(name,'expanded'),select=r['select'],audit=r['audit']))
    log=[]
    for generation in range(7):
        if generation:
            old=pool[:]
            for op in ('LS','CS'):
                tag=f'outer-{rep}-{generation}-{op}'
                context=[(p['skill'],means(p['select'])) for p in old]
                winner=max(old,key=lambda p:st.mean(p['select']))
                target=('Refine this parent: '+winner['skill'] if op=='LS' else 'Explore a different principle that covers weaknesses shared by the current pair.')
                prompt='Write ONE short actionable natural-language design skill for constructive optimization. No problem-specific sections. Include a workflow, general knowledge and a failure check. Output only skill text. '+target+' Current selection feedback: (skill, mean improvement for routing tour, capacitated routing, packing): '+json.dumps(context)
                skill=call(tag+'/propose',prompt,'skill')
                if not skill.strip(): raise ValueError('Empty outer proposal')
                rows=trajectory(tag,skill,3)
                r=best_at(rows,3);pool.append(dict(id=tag,skill=skill,select=r['select'],audit=r['audit']))
        first=max(pool,key=lambda p:st.mean(p['select']))
        second=max((p for p in pool if p is not first),key=lambda p:st.mean(envelope([first,p],'select')))
        pool=[first,second]
        log.append(dict(generation=generation,ids=[p['id'] for p in pool],select=envelope(pool,'select'),audit=envelope(pool,'audit')))
        dump(ROOT/f'outer-{rep}.json',log)

if __name__=='__main__':
    gw=Gateway(ROOT)
    if sys.argv[1]=='inner':
        with ThreadPoolExecutor(4) as ex: list(ex.map(inner,[(n,f,r) for r in (1,2) for n in SKILLS for f in ('short','expanded')]))
    elif sys.argv[1]=='format':
        with ThreadPoolExecutor(4) as ex: list(ex.map(inner,[(n,'workflow',r) for r in (1,2) for n in SKILLS]))
    elif sys.argv[1]=='outer':
        with ThreadPoolExecutor(2) as ex: list(ex.map(outer,[1,2]))
