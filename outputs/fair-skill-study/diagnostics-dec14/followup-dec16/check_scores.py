"""Standalone read-only verifier for the compact Skill-S outcome tables.
Usage: python3 check_scores.py [archive.zip or unzipped directory]
Python 3.9+ standard library. No keys, network access or model code required.
"""
import sys, json, io, csv, hashlib, itertools, zipfile, math
from pathlib import Path
from collections import defaultdict, Counter
from statistics import fmean, stdev
F=('tsp','cvrp','bp')
EPS=1e-9
def require(x,message='invalid data'):
    if not x:raise ValueError(message)
def best(weights,x):
    q=max(weights)
    return fmean(y for w,y in zip(weights,x) if w>=q-EPS)
def family_scores(block,positions=range(40)):
    r=range(3)
    entries=[[block[a+1,h+1]for h in r]for a in r]
    v=[[[float(t[f'test_{i+1:02d}'])for i in positions]for t in group]for group in entries]
    # Positions index the input CSV. The selected slice always starts at zero locally.
    positions=range(len(positions))
    u=[[fmean(float(t[f'val_{i+1:02d}'])for i in range(12)) for t in group]for group in entries]
    require(all(math.isfinite(z)and z>=-100 for group in v for slot in group for z in slot))
    averaged=[[fmean(t[i]for t in slot)for i in positions]for slot in v]
    means=list(map(fmean,averaged))
    setscore=fmean(max(a)for a in zip(*averaged))
    fixed=max(means)
    blind=best(list(map(fmean,u)),means)
    ho,fo=[],[]
    for held in r:
        x=[[fmean(v[k][h][i]for h in r if h!=held)for i in positions]for k in r]
        y=[slot[held]for slot in v]
        ho.append(fmean(best(a,b)for a,b in zip(zip(*x),zip(*y))))
        fo.append(best(list(map(fmean,x)),list(map(fmean,y))))
    return dict(set=setscore,fixed=fixed,gain=setscore-fixed,held_set=fmean(ho),held_fixed=fmean(fo),
                held_gain=fmean(ho)-fmean(fo),blind=blind,failed_programs=sum(-100 in t for group in v for t in group),
                failures=sum(t.count(-100)for group in v for t in group))
def close(a,b):
    require(abs(float(a)-float(b))<3e-7,f'recomputed {a}, expected {b}')
def regroup_family(block,penalty=-100):
    r=range(1,4)
    v={key:[float(t[f'test_{i+1:02d}'])for i in range(40)]for key,t in block.items()}
    if penalty!=-100:v={key:[penalty if x==-100 else x for x in scores]for key,scores in v.items()}
    sets=[];groups=[]
    for pi,eta in itertools.product(itertools.permutations(r),repeat=2):
        trio=[[(a+b+c)/3 for a,b,c in zip(v[i,1],v[j,2],v[k,3])] for i,j,k in zip(r,pi,eta)]
        sets.append(fmean(max(z)for z in zip(*trio)))
        groups.append(max(map(fmean,trio)))
    return dict(set=fmean(sets),fixed=fmean(groups),gain=fmean(sets)-fmean(groups))
def score_types(block,penalty):
    # Each family's size and input distribution cycle every four cases.
    def val(t,i):
        q=float(t[f'test_{i+1:02d}'])
        return penalty if q==-100 else q
    I=range(40);r=range(3)
    y=[[[val(block[k+1,h+1],i)for i in I]for h in r]for k in r]
    def result(held,parts):
        g=[h for h in r if h!=held]
        z=[held]if held is not None else list(r)
        values=[]
        for part in parts:
            def means(draws):
                return [fmean(y[k][h][i]for h in draws for i in part)for k in r]
            values.append(best(means(g),means(z)))
        return fmean(values)
    out={}
    for key,groups in [('set',[[i]for i in I]),('grouped',[range(k,40,4) for k in range(4)]),('fixed',[I])]:
        out[key]=result(None,groups)
        out['held_'+key]=fmean(result(h,groups)for h in r)
    for p in ('','held_'):
        out[p+'within']=out[p+'set']-out[p+'grouped']
        out[p+'between']=out[p+'grouped']-out[p+'fixed']
        out[p+'gain']=out[p+'within']+out[p+'between']
    return out

def check_choices(rows,decisions):
    from fractions import Fraction
    programs={r['id']:r for r in rows('supplement/depth_implementations')}
    marked=set()
    training=set()
    earlier=[]
    for obj in decisions:
        key=obj['id']
        require(key not in marked)
        marked.add(key)
        scores=obj['draft_scores']
        require(len(scores)==obj['depth'] in (2,4))
        require(obj['seed']in range(91701,91707)and obj['problem']in F)
        for series in scores:
            require(len(series)==28 and all(math.isfinite(v)and v>=-100 for v in series))
        means=[float(sum(map(Fraction,v),Fraction(0))/28) for v in scores]
        choice=1+min(range(len(scores)),key=lambda i:(scores[i].count(-100),-means[i],i))
        require(choice==obj['selected'])
        # The old check rounded the sum before division by 28.
        ref=[float(sum(map(Fraction,v),Fraction(0)))/28 for v in scores]
        check=1+min(range(len(scores)),key=lambda i:(scores[i].count(-100),-ref[i],i))
        require(check==obj['check_fmean'])
        if choice!=check:
            earlier.append((obj['seed'],obj['draw'],obj['role'],obj['problem'],choice,check))
            require(max(abs(x-y)for x,y in zip(scores[choice-1],scores[check-1]))<3e-14)
        if obj['role']=='test':
            target=programs.pop(key)
            require(choice==int(target['selected']) and target['code_sha']==obj['code_sha'])
            require(obj['problem']==target['problem']and len(scores)==int(target['drafts']))
        else:
            require(obj['role']=='train')
            training.add((obj['seed'],obj['draw'],obj['depth'],obj['problem']))
    require(not programs and len(marked)==1998)
    require(training==set(itertools.product(range(91701,91707),range(36),(2,4),F)))
    require(earlier==[(91706,24,'train','tsp',3,2)])
    print('Verified 1,998 choices from individual draft scores including the one rounding difference.')

def check_depth(rows,groups,winner):
    items={}
    for x in rows('supplement/depth_implementations'):
        require(x['id'] not in items)
        require(0<int(x['selected'])<=int(x['drafts']))
        items[x['id']]=x
    tables=defaultdict(dict)
    todo=set()
    for v in rows('supplement/depth_assignments'):
        s=int(v['seed']);m=v['method'];f=v['problem'];i=int(v['slot']);j=int(v['draw'])
        label=(s,m,f)
        obs=items[v['id']]
        require(obs['problem']==f and int(m[-1])==int(obs['drafts']))
        require((i,j)not in tables[label])
        tables[label][i,j]=obs
        todo.add(v['id'])
    require(todo==set(items))
    checks=set()
    scores={}
    for v in rows('supplement/depth_seeds'):
        s=int(v['seed']);m=v['method']
        training,cap,testing=map(int,m.split('-'))
        close(v['drafts'],training*cap*3)
        close(v['train_calls'],training*cap*3+cap//2-1)
        close(v['test_calls'],testing*27)
        require((s,m)not in checks)
        checks.add((s,m))
        a=[]
        for f in F:
            table=tables[s,m,f]
            require(len(table)==9)
            q=family_scores(table)
            a.append(q)
            close(q['set'],v[f+'_set'])
            for key,entry in table.items():
                if m=='2-36-2':
                    match=groups[('confirm',36,s,winner),f][key]
                    for field in match:
                        if field.startswith(('test_','val_')):close(match[field],entry[field])
                        elif field!='id':require(match[field]==entry[field])
                if m.endswith('-4'):
                    first=tables[s,m[:-1]+'2',f][key]
                    require(entry['prefix_sha']==first['prefix_sha'] and entry['skill_sha']==first['skill_sha'])
                    if int(entry['selected'])<3:
                        require(all(first[k]==entry[k]for k in first if k not in ('id','drafts')))
        scores[s,m]={f+'_set':r['set'] for f,r in zip(F,a)}
        for k in a[0]:
            agg=sum if k in ('failed_programs','failures') else fmean
            scores[s,m][k]=agg(q[k]for q in a)
            close(scores[s,m][k],v[k])
    require(len(tables)==90)
    require(checks==set(itertools.product(range(91701,91707),('2-36-2','4-36-2','4-18-2','2-36-4','4-36-4'))))
    seen=set()
    for r in rows('supplement/depth_programs'):
        s,h,p,i,j=int(r['seed']),int(r['train']),r['problem'],int(r['slot']),int(r['draw'])
        require((s,h,p,i,j)not in seen)
        seen.add((s,h,p,i,j))
        v=[]
        for d in (2,4):
            u=tables[s,str(h)+'-36-'+str(d),p][i,j]
            close(u['selected'],r['h'+str(d)])
            v.append(fmean(float(u[f'test_{k+1:02d}'])for k in range(40)))
            close(v[-1],r['test'+str(d)])
        close(r['late'],int(r['h4'])>2)
        close(r['improves'],v[1]>v[0]+1e-8)
        close(r['declines'],v[1]<v[0]-1e-8)
    require(len(seen)==324)
    pairs={'training':('4-36-2','2-36-2'),'equal_code':('4-18-2','2-36-2'),
           'extra_outer':('4-36-2','4-18-2'),'test_short':('2-36-4','2-36-2'),
           'test_long':('4-36-4','4-36-2'),'training_deep_test':('4-36-4','2-36-4'),
           'interaction':('test_long','test_short')}
    pending=set(itertools.product(pairs,scores[91701,'2-36-2']))
    def difference(s,key,k):
        a,b=pairs[key]
        if key=='interaction':return difference(s,a,k)-difference(s,b,k)
        return scores[s,a][k]-scores[s,b][k]
    for r in rows('supplement/depth_pairs'):
        k,label=r['metric'],r['label']
        if k not in scores[91701,'2-36-2']:continue
        require(pairs[label]==(r['first'],r['second'])and(label,k)in pending)
        pending.remove((label,k))
        check_paired_values(r,[difference(s,label,k)for s in range(91701,91707)])
    require(not pending)
    totals=set(m for _,m in scores)
    for r in rows('supplement/depth_summary'):
        m=r['method']
        totals.remove(m)
        require(int(r['n'])==6)
        for k in scores[91701,m]:close(fmean(scores[s,m][k]for s in range(91701,91707)),r[k])
    require(not totals)
    print('Checked all 30 depth outcomes, 324 matched extensions, budgets and paired intervals.')

def check_first(rows,groups,winner):
    flat=defaultdict(dict)
    for item in rows('supplement/first_h1'):
        k=('confirm',36,int(item['seed']),item['method'])
        a=(k,item['problem']);position=(int(item['slot']),int(item['draw']))
        require(position not in flat[a])
        # H1 has no selection trials. Use zero placeholders only for the unused blind score.
        flat[a][position]={**item,**{f'val_{i+1:02d}':0 for i in range(12)}}
    require(len(flat)==72 and all(len(v)==9 for v in flat.values()))
    visited=set()
    for r in rows('supplement/first_programs'):
        key=(('confirm',36,int(r['seed']),r['method']),r['problem'])
        pos=int(r['slot']),int(r['draw'])
        require((key,pos)not in visited)
        visited.add((key,pos))
        old,new=[[float(data[key][pos][f'test_{v+1:02d}'])for v in range(40)]for data in (flat,groups)]
        delta=fmean(new)-fmean(old)
        for field,value in [('first',fmean(old)),('retained',fmean(new)),('difference',delta),
            ('first_failed',int(-100 in old)),('retained_failed',int(-100 in new)),
            ('better',int(delta>EPS)),('worse',int(delta<-EPS))]:close(value,r[field])
        if int(r['draft'])==1 or not int(r['different']):
            for x,y in zip(old,new):close(x,y)
    require(len(visited)==648)
    checks=set();scores={}
    for v in rows('supplement/first_seeds'):
        d=int(v['depth'])
        k=('confirm',36,int(v['seed']),v['method'])
        require((k,d)not in checks)
        checks.add((k,d))
        a=[family_scores((flat if d==1 else groups)[k,f])for f in F]
        row=scores[int(v['seed']),v['method'],d]={}
        for z,f in zip(a,F):
            close(v[f+'_set'],z['set'])
            row[f+'_set']=z['set']
        for label in a[0]:
            if label=='blind':continue
            combine=sum if label in ('failures','failed_programs') else fmean
            row[label]=combine(s[label]for s in a)
            close(row[label],v[label])
    require(checks=={(('confirm',36,s,m),d) for s,m,d in itertools.product(range(91701,91707),('start','set','informed',winner),(1,2))})
    todo=set(itertools.product(('start','set','informed',winner),row))
    for r in rows('supplement/first_pairs'):
        m,k=r['method'],r['metric']
        todo.remove((m,k))
        check_paired_values(r,[scores[s,m,2][k]-scores[s,m,1][k]for s in range(91701,91707)])
    require(not todo)
    todo={(m,d)for s,m,d in scores}
    for r in rows('supplement/first_summary'):
        m,d=r['method'],int(r['depth'])
        todo.remove((m,d))
        require(int(r['n'])==6)
        for k in row:close(fmean(scores[s,m,d][k]for s in range(91701,91707)),r[k])
    require(not todo)
    print('The first-draft and matched revision scores passed for all four methods.')

def check_interleaved(rows):
    # Recompute the fresh arm scores using only numerical per-program data.
    groups=defaultdict(dict)
    for item in rows('supplement/paired_programs'):
        s=int(item['seed']);m=item['condition'];p=item['problem']
        pos=int(item['slot']),int(item['draw'])
        require(pos not in groups[s,m,p])
        groups[s,m,p][pos]={**item,**{f'val_{i+1:02d}':0 for i in range(12)}}
    require(len(groups)==36 and all(len(group)==9 for group in groups.values()))
    old={(int(row['seed']),row['condition']):float(row['set'])for row in rows('supplement/rules_seeds')if row['method']=='opt'}
    new={}
    for saved in rows('supplement/paired_seeds'):
        s,m=int(saved['seed']),saved['condition']
        require((s,m)in old and (s,m)not in new)
        fam=[family_scores(groups[s,m,p])for p in F]
        for name in fam[0]:
            if name=='blind':continue
            agg=sum if name in ('failed_programs','failures')else fmean
            close(agg(q[name]for q in fam),saved[name])
        val=fmean(q['set']for q in fam)
        close(abs(val-old[s,m]),saved['abs_change'])
        new[s,m]=val
    require(len(new)==12 and set(new)==set(old))
    seeds=sorted({s for s,m in new})
    spread=lambda method,ids:stdev(new[s,method]for s in ids)
    for v in rows('supplement/paired_summary'):
        close(spread(v['condition'],seeds),v['sd'])
    effect=lambda ids:spread('clarified',ids)-spread('original',ids)
    omit=[effect([i for i in seeds if i!=j])for j in seeds]
    summary,=list(rows('supplement/paired_spread'))
    for k,v in [('diff',effect(seeds)),('omit_min',min(omit)),('omit_max',max(omit))]:close(summary[k],v)
    print('Interleaved SkillOpt readouts and standard deviations verified.')

def check_rewrites(rows,groups,stage,chosen):
    def result(block,count,draw_count):
        require(set(block)==set(itertools.product(range(1,4),range(1,draw_count+1))))
        viable=list(itertools.combinations(range(1,draw_count+1),count))
        curves=[]
        for draw in itertools.product(viable,repeat=3):
            byslot=[[fmean(float(block[slot,h][f'val_{j:02d}'])for h in pick)
                     for j in range(1,13)]for slot,pick in enumerate(draw,1)]
            top=fmean(max(col)for col in zip(*byslot))
            fixed=max(map(fmean,byslot))
            curves.append((top,fixed,top-fixed))
        return dict(zip(('set','fixed','gain'),map(fmean,zip(*curves))))
    source='supplement/'+stage+'_rewrite_'
    saved=defaultdict(dict)
    for v in rows(source+'saved'):
        key=stage,36,int(v['seed']),v['method']
        idx=key,v['problem']
        pos=int(v['slot']),int(v['draw'])
        require(pos not in saved[idx] and v['skill_sha']==groups[idx][pos]['skill_sha'])
        saved[idx][pos]=v
    included={'set','opt','prior','rewrite','transfer'}if stage=='dev'else {'set','informed',chosen}
    checkable={k for k,p in groups if k[0]==stage and k[3]in included}
    require({k for k,p in saved}==checkable)
    last={(int(t['seed']),t['method']):t for t in rows(stage+'-curves') if int(t['budget'])==36}
    accum=defaultdict(list)
    for v in rows(source+'seeds'):
        m=v['method'];s=int(v['seed']);n=int(v['n'])
        require(n==(1 if m in ('informed','opt')else 2))
        k=stage,36,s,m
        require(k in checkable)
        checkable.remove(k)
        for suffix,count in [('_',n),('_one_',1)]:
            for key,data,r in [('saved',saved,n),('fresh',groups,3)]:
                measured=[result(data[k,p],count,r) for p in F]
                for field in ('set','fixed','gain'):
                    close(fmean(u[field]for u in measured),v[key+suffix+field])
            for field in ('set','fixed','gain'):
                close(float(v['fresh'+suffix+field])-float(v['saved'+suffix+field]),v['shift'+suffix+field])
        for field in ('set','fixed','gain'):close(v['saved_'+field],last[s,m][field])
        accum[m].append(v)
    require(not checkable)
    for r in rows(source+'summary'):
        v=accum.pop(r['method'])
        require(len(v)==(3 if stage=='dev'else 6))
        require(int(r['drops'])==sum(float(w['shift_set'])< -1e-8 for w in v))
        for f in set(r)-{'method','drops'}:close(fmean(float(w[f])for w in v),r[f])
    require(not accum)
    print('Checked saved code and fresh code on identical selection cases for',stage)

def check_independent(rows,history,selection,panel,required=tuple(range(91701,91707))):
    # This supplementary control changes the proposals while preserving selection.
    blocks=defaultdict(dict)
    for row in rows('supplement/independent_programs'):
        key=(int(row['seed']),row['method'],row['problem'])
        pos=(int(row['slot']),int(row['draw']))
        require(pos not in blocks[key] and all(1<=u<=3 for u in pos))
        blocks[key][pos]=row
    results=list(rows('supplement/independent_seeds'))
    expected=set(itertools.product(required,('independent','direct')))
    require(len(results)==len(expected)==2*len(history) and len(blocks)==3*len(expected))
    for row in results:
        s,m=int(row['seed']),row['method']
        require((s,m)in expected);expected.remove((s,m))
        families=[family_scores(blocks[s,m,p]) for p in F]
        for p,obs in zip(F,families):close(obs['set'],row[p+'_set'])
        for k in families[0]:
            agg=sum if k in ('failed_programs','failures') else fmean
            close(agg(z[k]for z in families),row[k])
        by_slot=[{blocks[s,m,p][slot,d]['skill_sha'] for p in F for d in range(1,4)}for slot in range(1,4)]
        require(all(len(a)==1 for a in by_slot))
        close(len(set.union(*by_slot)),row['unique'])
        if m=='direct':require(len(set.union(*by_slot))==1)
        close(row['train_calls'],233 if m=='independent' else 0);close(row['test_calls'],54)
    require(not expected)
    adj=[neighborhood(selection[j::3],panel[40*j:40*(j+1)])for j in range(3)]
    pre=list(rows('supplement/independent_retrieval'))
    require(len(pre)==len(required)and {int(z['seed'])for z in pre}==set(required))
    alternatives=0
    for row in pre:
        s=int(row['seed']);out=history[str(s)]
        draws=out['candidates'];records=out['records'];active=[]
        require(len(out['rounds'])==6 and len(draws)==18 and len(records)==36)
        for g,(survivors,merit) in enumerate(out['rounds']):
            fresh=[f's{n+1:02d}'for n in range(g*3,g*3+3)]
            for n,z in enumerate(fresh):
                require(draws[z]==[str(6*g+2*n),str(6*g+2*n+1)])
            alternatives+=select_again(records,active+fresh,draws,survivors,merit)
            active=survivors
        first=[records[draws[k][0]] for k in active]
        score=defaultdict(list)
        for j,p in enumerate(F):
            block=blocks[s,'independent',p]
            require([a['skill_sha']for a in first]==[block[z,1]['skill_sha']for z in range(1,4)])
            policy=policy_ids([a['selection'][j::3]for a in first],adj[j])
            for i,both in enumerate(policy):
                for name,selected in zip(('family','near'),both):
                    score[name].append(fmean(float(block[z+1,d][f'test_{i+1:02d}'])for z in selected for d in range(1,4)))
            for name in score:close(fmean(score[name][-40:]),row[name+'_'+p])
        for name in score:close(fmean(score[name]),row[name])
    print(f'Checked {len(results)} fixed-hint and independent-proposal readouts, {6*len(required)} survivor choices, {alternatives} possible combinations and pre-selection scores.')

def check_proposal_controls(rows,groups):
    """Rebuild the independent-control diagnostics from individual programs."""
    extra=defaultdict(dict)
    for r in rows('supplement/independent_programs'):
        p=(int(r['seed']),r['method'],r['problem'])
        pos=(int(r['slot']),int(r['draw']))
        require(pos not in extra[p])
        extra[p][pos]=r
    seeds=range(91701,91707)
    controls=('informed','transfer','direct')
    expected=set(itertools.product(seeds,controls+('independent',),(-100,-25)))
    observed={}
    for r in rows('supplement/independent_robustness'):
        s,m,p=int(r['seed']),r['method'],int(r['penalty'])
        require((s,m,p)in expected)
        expected.remove((s,m,p))
        block=[groups[('confirm',36,s,m),f] if m in ('informed','transfer') else extra[s,m,f] for f in F]
        typed=[score_types(a,p)for a in block]
        alt=[regroup_family(a,p)for a in block]
        agg={k:fmean(a[k]for a in typed)for k in typed[0]}
        for name in ('set','fixed','gain'):
            agg['arbitrary_'+name]=fmean(a[name]for a in alt)
            agg['excess_'+name]=agg[name]-agg['arbitrary_'+name]
        for name,val in agg.items():close(val,r[name])
        observed[s,m,p]=agg
    require(not expected)
    expected=set(itertools.product(controls,(-100,-25),agg))
    for r in rows('supplement/independent_contrasts'):
        m,p,k=r['second'],int(r['penalty']),r['metric']
        require(r['first']=='independent'and(m,p,k)in expected)
        expected.remove((m,p,k))
        diffs=[observed[s,'independent',p][k]-observed[s,m,p][k] for s in seeds]
        check_paired_values(r,diffs)
        omit=[fmean(diffs[:i]+diffs[i+1:])for i in range(6)]
        close(min(omit),r['omit_low']);close(max(omit),r['omit_high'])
    require(not expected)
    print('Checked the proposal controls, both failure penalties, all 108 paired contrasts and omissions.')

def check_flow(rows,groups):
    blocks=defaultdict(dict)
    for entry in rows('supplement/flow_programs'):
        s,m=int(entry['seed']),entry['method']
        key=int(entry['slot']),int(entry['draw'])
        require(key not in blocks[s,m] and all(1<=n<=3 for n in key))
        require(entry['skill_sha']==groups[('confirm',36,s,m),'tsp'][key]['skill_sha'])
        blocks[s,m][key]=entry
    require(len(blocks)==24 and all(len(a)==9 for a in blocks.values()))
    labels=('20x5','20x10','20x20')
    seen=set();mean_scores=defaultdict(list)
    for tag in ('flow_seeds','flow_families'):
        for row in rows('supplement/'+tag):
            s,m,which=int(row['seed']),row['method'],row.get('group','all')
            require((s,m,which) not in seen)
            seen.add((s,m,which))
            start=0 if which=='all' else labels.index(which)*10
            pos=range(30) if which=='all' else range(start,start+10)
            q=family_scores(blocks[s,m],pos)
            for stat,v in q.items():close(v,row[stat])
            mean_scores[m,which].append(q)
    require(len(seen)==96)
    for tag in ('flow_summary','flow_family_summary'):
        for row in rows('supplement/'+tag):
            z=mean_scores.pop((row['method'],row.get('group','all')))
            require(len(z)==6)
            for k in z[0]:close(fmean(u[k]for u in z),row[k])
    require(not mean_scores)
    print('Verified all 216 scheduling assignments against the same skill texts, 30 test scores each.')

def check_screen(rows):
    groups=defaultdict(dict)
    for r in rows('supplement/screen_programs'):
        block=groups[int(r['seed']),r['problem']]
        idx=(int(r['slot']),int(r['draw']))
        require(idx not in block)
        block[idx]=r
    means=[];seeds=set()
    for r in rows('supplement/screen_seeds'):
        s=int(r['seed']);require(s not in seeds)
        seeds.add(s)
        fam=[family_scores(groups[s,p])for p in F]
        for name in fam[0]:
            agg=sum if name in ('failed_programs','failures')else fmean
            close(agg(q[name]for q in fam),r[name])
        for p,q in zip(F,fam):close(q['set'],r[p+'_set'])
        close(r['test_calls'],54);close(r['train_calls'],238)
        close(float(r['train_tokens'])+float(r['test_tokens']),r['tokens'])
        means.append(r)
    require(seeds==set(range(91701,91707))and len(groups)==18)
    out,=list(rows('supplement/screen_summary'))
    for k in set(out)-{'method','n'}:close(fmean(float(r[k])for r in means),out[k])
    require(len(list(rows('supplement/screen_rounds')))==30)
    print('Checked six two-stage proposal runs, including 162 test programs.')

def check_gates(rows):
    for arm in ('informed','native'):
        chain=defaultdict(list)
        for data in rows('supplement/gate_'+arm):
            require(data['method']==arm)
            chain[int(data['seed']),int(data['chain'])].append(data)
        require(set(chain)==set(itertools.product(range(91701,91707),range(1,4))))
        for entries in chain.values():
            require([x['stage']for x in entries]==['fast-1','fast-2','fast-3','fast-4','slow-2','fast-5',
                'fast-6','slow-3','fast-7','fast-8','slow-4'])
            prev=float(entries[0]['prior'])
            for x in entries:
                close(x['prior'],prev)
                accept=x['action'].startswith('accept')
                require(accept==bool(int(x['accepted'])))
                if x['candidate']:
                    cand=float(x['candidate'])
                    close(x['soft'],(100+cand)/10000)
                    close(x['change'],cand-prev)
                    require(0<=float(x['hard'])<=1)
                    close(36*float(x['hard']),round(36*float(x['hard'])))
                    if abs(cand-prev)>1.01e-7:require(accept==(cand>prev))
                    if accept:prev=cand
                else:require(not accept)
                close(x['retained'],prev)
    print('Checked 396 SkillOpt opportunities after initialization in the two fresh-seed comparisons.')

def train_statistics(blocks,part):
    # Training cases alternate TSP, CVRP, packing. Progress cases are contiguous by family.
    count={'design':28,'selection':12,'progress':40}[part]
    rows=[[item[part] for item in block] for block in blocks]
    require(all(len(z)==3*count and all(math.isfinite(v) and v>=-100 for v in z)
                for block in rows for z in block))
    v=[[fmean(x)for x in zip(*group)]for group in rows]
    out={'invalid':sum(x.count(-100)for g in rows for x in g)}
    for j,p in enumerate(F):
        u=[z[count*j:count*(j+1)]if part=='progress' else z[j::3]for z in v]
        average=fmean(max(x)for x in zip(*u))
        fixed=max(fmean(x)for x in u)
        out[p+'_set']=average
        out[p+'_fixed']=fixed
        out[p+'_gain']=average-fixed
    for name in ('set','fixed','gain'):out[name]=fmean(out[p+'_'+name]for p in F)
    return out

def weighted_scores(z):
    require(len(z)==120)
    return .5*(fmean(z[:84])+fmean(z[84:]))

def select_again(records,pool,draws,nominated,reported):
    # Pure Python implementation of the 3-of-6 survivor rule, independent of the trainer.
    ids=[];unique=set();v={};low={};failing={};individual={}
    for name in pool:
        obs=[records[k]for k in draws[name]]
        h=obs[0]['skill_sha']
        require(h==obs[1]['skill_sha'])
        if h in unique:continue
        unique.add(h)
        ids.append(name)
        a,b=[r['design']+r['selection']for r in obs]
        v[name]=(a,b)
        failing[name]=int(-100 in a[:84] or -100 in b[:84])
        low[name]=[.375*(x+y)+.25*min(x,y)for x,y in zip(a,b)]
        individual[name]=weighted_scores(low[name])
    size=min(3,len(ids))
    def rate(team):
        coverage=weighted_scores([max(r)for r in zip(*(low[k]for k in team))])
        checks=[]
        for bits in itertools.product(range(2),repeat=size):
            first=[v[k][b]for k,b in zip(team,bits)]
            second=[v[k][1-b]for k,b in zip(team,bits)]
            trial=[]
            for a,b in zip(zip(*first),zip(*second)):
                limit=max(a)-EPS
                winners=[y for x,y in zip(a,b)if x>=limit]
                trial.append(sum(winners)/len(winners))
            checks.append(weighted_scores(trial))
        return (-sum(failing[k]for k in team),(coverage+fmean(checks))/2,
                fmean(individual[k]for k in team))
    options={team:rate(team)for team in itertools.combinations(ids,size)}
    kept=tuple(nominated[:size])
    require(kept in options and len(nominated)==3)
    expected=[k for k in pool if k not in kept][:3-size]
    require(nominated[size:]==expected)
    q=options[kept]
    close(q[1],reported)
    # Allow floating-point differences when comparing equal merits.
    require(q[0]==max(v[0]for v in options.values()))
    close(q[1],max(v[1]for v in options.values()if v[0]==q[0]))
    return len(options)

def check_training(data,targets,groups=None):
    records=data['records']
    used=set();actual={};nchoices=0
    for stage,s,m,h,b,points in data['curves']:
        key=stage,s,m,h,b
        require(key in targets and key not in actual)
        actual[key]=points
        target=targets[key]
        require(len(points)==3)
        count=1 if m in ('opt','informed')else 2
        for block in points:
            require(len(block)==count and len({records[k]['skill_sha']for k in block})==1)
            for k in block:
                require(records[k]['seed']==s)
                used.add(k)
        blocks=[[records[k]for k in block]for block in points]
        for phase in (('design','selection','progress')if stage=='abc'else ('selection',)):
            scores=train_statistics(blocks,phase)
            if stage=='abc':
                for label,val in scores.items():close(val,target[phase+'_'+label])
            else:
                for label in ('set','fixed','gain'):close(scores[label],target[label])
        if groups is not None and (b in (36,72,144)) and (m!='opt' or b==h):
            for p in F:
                test=groups[(stage,b,s,m),p]
                for i,block in enumerate(blocks,1):
                    for j in range(1,4):require(test[i,j]['skill_sha']==block[0]['skill_sha'],'exported skill order')
    require(set(targets)==set(actual),'training checkpoint coverage')
    seen=set();prev={};draws={}
    for stage,s,m,g,proposed,retained,metric in data['choices']:
        group=stage,s,m
        require(g==len(prev.get(group,[]))and len(proposed)==3)
        base=prev.setdefault(group,[])
        live=base[-1]if base else []
        pool=live.copy()
        registry=draws.setdefault(group,{})
        for name,op,ids in proposed:
            require(name==f's{len(registry)+1:02d}'and len(set(ids))==len(ids)==2)
            require(all(records[k]['seed']==s for k in ids))
            require(op in ('initial','CS','LS','LR','SYN'))
            used.update(ids)
            registry[name]=ids
            pool.append(name)
        nchoices+=select_again(records,pool,registry,retained,metric)
        key=stage,s,m,36,6*(g+1)
        require(actual[key]==[registry[k]for k in retained])
        seen.add(key)
        base.append(retained)
    require(seen=={k for k in actual if k[0]!='abc' and k[2]not in ('opt','informed')})
    require(used==set(records)and all(len(v)==6 for v in prev.values()))
    print(f'Checked {len(actual)} training checkpoints and {len(seen)} survivor decisions across {nchoices} possible combinations.')

def neighborhood(training,target):
    # Score lookup uses visible features only, determined before the new program was written.
    if training[0]['family']=='bp':return [()]*40
    from statistics import pstdev
    def features(c):
        points=c['coordinates']
        n=len(points)
        lengths=[[math.dist(a,b)for j,b in enumerate(points)if j!=i]for i,a in enumerate(points)]
        vals=[math.log(n),math.sqrt(n)*fmean(map(min,lengths))/max(fmean(map(fmean,lengths)),1e-12)]
        if c['family']=='cvrp':
            vals.append(sum(c['demands'])/((n-1)*c['capacity']))
        return vals
    train=list(map(features,training))
    scale=[pstdev(z)or 1. for z in zip(*train)]
    def nearest(v):
        d=[sum(((a-b)/r)**2 for a,b,r in zip(u,v,scale))for u in train]
        return sorted(range(12),key=d.__getitem__)[:3]
    return [nearest(features(x))for x in target]

def policy_ids(vals,nearby):
    mu=list(map(fmean,vals))
    def winners(y):
        limit=max(y)-EPS
        return tuple(i for i in range(3) if y[i]>=limit)
    team=winners(mu)
    return [(team,winners([(mu[i]+fmean(vals[i][k]for k in q))*.5 for i in range(3)])if q else team)
            for q in nearby]

def check_use(train,selection,panel,groups,observed):
    require(len(selection)==36 and len(panel)==120)
    adj=[neighborhood(selection[j::3],panel[40*j:40*(j+1)])for j in range(3)]
    curves={(s,m):x for a,s,m,h,b,x in train['curves']if a=='confirm' and b==36}
    recorded=set()
    for exp in train['prewrite']:
        s,m=exp['seed'],exp['method']
        key=s,m
        require(key not in recorded);recorded.add(key)
        old=exp['first']
        if key in curves:
            require(old==[train['records'][slot[0]]['selection']for slot in curves[key]])
        if m=='start':require(all(x==0 for row in old for x in row))
        values=defaultdict(list)
        for i,p in enumerate(F):
            block=groups[('confirm',36,s,m),p]
            require(exp['hashes']==[block[j,1]['skill_sha']for j in range(1,4)])
            def getpart(prefix,n):
                return [[[float(block[j,r][f'{prefix}_{q:02d}'])for q in range(1,n+1)]
                         for r in range(1,4)]for j in range(1,4)]
            val=getpart('val',12);tst=getpart('test',40)
            pre=policy_ids([a[i::3]for a in old],adj[i])
            for t,members in enumerate(pre):
                for label,winners in zip(('family','near'),members):
                    for j in range(3):
                        close(exp[label][j][i*40+t],(j in winners)/len(winners))
                    values['one_'+label].append(fmean(tst[j][d][t] for j in winners for d in range(3)))
            for combo in itertools.product(range(3),repeat=3):
                which=policy_ids([v[k]for v,k in zip(val,combo)],adj[i])
                for t,(fixed,nearby) in enumerate(which):
                    u=[x[k][t]for x,k in zip(tst,combo)]
                    scores=dict(family=fmean(u[j]for j in fixed),near=fmean(u[j]for j in nearby),oracle=max(u))
                    scores['usable']=scores['oracle']if p!='bp'else scores['family']
                    for name,q in scores.items():
                        values['post_'+name].append(q)
                        if len(set(combo))==1:values['aligned_'+name].append(q)
                    values['changed_choice'].append(float(fixed!=nearby))
                    values['oracle_fail_rate'].append(float(max(u)==-100))
        stats={k:fmean(v)for k,v in values.items()}
        for label in ('near','oracle','usable'):
            stats[label+'_over_family']=stats['post_'+label]-stats['post_family']
        require(set(observed[key])-{'seed','method'}==set(stats))
        for k,q in stats.items():close(q,observed[key][k])
    require(set(observed)==recorded)
    print(f'Checked blind skill choices and practical program selection for {len(recorded)} sets.')

def check_paired_values(r,y):
    from statistics import median
    n=len(y)
    require(n==int(r['n'])and n in (3,6))
    avg=fmean(y)
    # Two-sided 95% Student t, df 2 for the pilot or df 5 for the new comparison.
    half={3:4.302652729749464,6:2.570581835636305}[n]*stdev(y)/math.sqrt(n)
    perm=fmean(abs(fmean(u*v for u,v in zip(sign,y)))>=abs(avg)-EPS
                for sign in itertools.product((-1,1),repeat=n))
    stats=dict(mean=avg,lo=avg-half,hi=avg+half,median=median(y),minimum=min(y),maximum=max(y),
               wins=sum(x>EPS for x in y),losses=sum(x<-EPS for x in y),ties=sum(abs(x)<=EPS for x in y),
               sd=stdev(y),flip=perm)
    for label,v in stats.items():close(v,r[label])

def check_main_pairs(rows,raw,stages):
    """Rebuild the score differences, t intervals and exact sign-flip fractions."""
    verified=set()
    for stage in stages:
        for r in rows('supplement/'+stage+'_pairs'):
            key=r['metric']
            if key not in ('set','fixed','gain','held_set','held_fixed','held_gain','blind','tsp_set','cvrp_set','bp_set'):continue
            if r.get('cohort','all')!='all':continue
            a,b=r['first'],r['second']
            cap=int(r.get('budget','36'))
            seeds=sorted(s for u,c,s,m in raw if u==stage and c==cap and m==a)
            y=[raw[stage,cap,s,a][key]-raw[stage,cap,s,b][key]for s in seeds]
            require(len(y)==(3 if stage=='dev'else 6))
            check_paired_values(r,y)
            k=stage,a,b,cap,key
            require(k not in verified);verified.add(k)
    for cap in (36,72,144):
        for key in ('set','fixed','gain','held_gain'):
            require(('abc','set','opt',cap,key)in verified)
    if 'confirm' in stages:
        for key in ('set','fixed','gain','held_gain'):
            require(('confirm','transfer','informed',36,key)in verified)
    print(f'Checked {len(verified)} paired comparisons including the intervals and win counts.')

def check_precheck(rows,train,groups):
    evidence={}
    for r in rows('supplement/precheck_design'):
        key=(int(r['seed']),r['method'],r['problem'],int(r['slot']),int(r['draw']))
        require(key not in evidence)
        v=[float(r[f'd{k+1:02d}']) for k in range(28)]
        bad=any(q==-100 for q in v)
        off=bad or fmean(v)<0
        require(int(r['disabled'])==int(off))
        evidence[key]=off,bad
    count=len(train['prewrite'])
    require(count>0 and len(evidence)==27*count)
    saved={(int(rec['seed']),rec['method']):rec for rec in rows('supplement/precheck_seeds')}
    require(len(saved)==count)
    for record in train['prewrite']:
        s,m=record['seed'],record['method']
        z=saved.pop((s,m))
        for kind in ('family','near'):
            totals=Counter()
            for i,problem in enumerate(F):
                for (a,h),v in groups[('confirm',36,s,m),problem].items():
                    off,invalid=evidence[s,m,problem,a,h]
                    for k in range(40):
                        y=float(v[f'test_{k+1:02d}'])
                        w=record[kind][a-1][40*i+k]/360
                        totals[kind]+=w*y
                        totals[kind+'_guard']+=0. if off else w*y
                        totals[kind+'_fallback']+=w*off
                        totals[kind+'_design_error']+=w*invalid
                        totals[kind+'_test_error']+=w*(y==-100)
                        totals[kind+'_kept_error']+=w*(y==-100 and not off)
            for label,val in totals.items():close(val,z[label])
    require(not saved)
    print(f'Checked the reference fallback for all {count} preselected sets using 28 design scores per program.')
def reference_states(case):
    """Independently identify the legal choices available along the reference path."""
    kind=case['family']
    if kind=='bp':
        free=[]
        cap=case['capacity']
        for item in case['items']:
            options={x for x in free if x>=item}|{cap}
            if len(options)>=2:yield options
            best_space=min(options)
            if best_space!=cap:free.remove(best_space)
            free.append(best_space-item)
        return
    points=case['coordinates']
    nodes=set(range(1,len(points)))
    where=0
    budget=case.get('capacity',0)
    while nodes:
        avail=nodes if kind=='tsp' else {x for x in nodes if case['demands'][x]<=budget}
        if not avail:
            require(kind=='cvrp'and where!=0)
            where=0
            budget=case['capacity']
            continue
        options=avail|({0}if kind=='cvrp'and where else set())
        if len(options)>=2:yield options
        where=min(avail,key=lambda x:(math.dist(points[where],points[x]),x))
        nodes.remove(where)
        if kind=='cvrp':budget-=case['demands'][where]

def check_decisions(stage,rows,panel,decisions,groups):
    eligible={p:[list(reference_states(v))for v in panel if v['family']==p]for p in F}
    data={};uses=set()
    for p in F:
        require(len(eligible[p])==40)
        for code,case_list in decisions[p].items():
            require(len(case_list)==40)
            flat=[]
            for choices,r in zip(eligible[p],case_list):
                if r is None:
                    flat.extend([-1]*len(choices))
                else:
                    require(len(choices)==len(r)and all(a in opt for a,opt in zip(r,choices)))
                    flat.extend(r)
            data[p,code]=flat
    def compare(a,b):
        if b is None:require(a=='')
        else:close(a,b)
    by=defaultdict(dict)
    for r in rows('supplement/behavior_'+stage+'_seeds'):
        s,m,p=int(r['seed']),r['method'],r['problem']
        require(r['stage']==stage and s not in by[m,p])
        g=groups[(stage,36,s,m),p]
        require(len(g)==9)
        close(r['texts'],len({u['skill_sha']for u in g.values()}))
        close(r['programs'],len({u['code_sha']for u in g.values()}))
        vals={k:data[p,a['code_sha']]for k,a in g.items()}
        uses.update((p,a['code_sha'])for a in g.values())
        n=sum(map(len,eligible[p]))
        require(n>0 and all(len(v)==n for v in vals.values()))
        counts=[Counter(),Counter()]
        complete=0
        order=sorted(g)
        comparisons=[(i,j,int(i[0]!=j[0])) for i,j in itertools.combinations(order,2)if i[1]!=j[1]]
        require(len(comparisons)==27 and sum(c for i,j,c in comparisons)==18)
        for actions in zip(*(vals[q] for q in order)):
            ok=min(actions)>=0
            complete+=ok
            action=dict(zip(order,actions))
            for i,j,c in comparisons:
                if action[i]<0 or action[j]<0:counts[c]['missing']+=1
                elif action[i]!=action[j]:
                    counts[c]['unequal']+=1
                    counts[c]['clean']+=ok
        d=dict(eligible=n,complete=complete,usable=complete/n)
        bounds=[]
        for i,(k,N) in enumerate((('within',9),('between',18))):
            count=counts[i]
            d[k]=count['clean']/(N*complete) if complete else None
            bounds.append((count['unequal']/(N*n),(count['unequal']+count['missing'])/(N*n)))
        d['excess']=d['between']-d['within'] if complete else None
        d['lower']=bounds[1][0]-bounds[0][1]
        d['upper']=bounds[1][1]-bounds[0][0]
        for k,v in d.items():compare(r[k],v)
        by[m,p][s]=d
    require(set(data)==uses)
    for r in rows('supplement/behavior_'+stage+'_summary'):
        require(r['stage']==stage)
        group=by.pop((r['method'],r['problem']))
        l=list(group.values())
        a=[v for v in l if v['complete']]
        require(len(l)==int(r['seeds'])==6 and len(a)==int(r['usable_seeds']))
        close(r['positive'],sum(v['excess']>1e-10 for v in a))
        close(r['eligible'],l[0]['eligible'])
        close(r['complete_rate'],fmean(v['usable']for v in l))
        for k in ('lower','upper'):close(r[k],fmean(v[k]for v in l))
        for k in ('within','between','excess'):compare(r[k],fmean(v[k]for v in a)if a else None)
    require(not by)
    print(f'Checked {len(data)} reference-state traces in {stage} including legal actions, coverage and disagreement bounds.')

def check_streams(rows,streams,groups,train,seeds=tuple(range(91701,91707))):
    from bisect import bisect_left,insort
    baseline={}
    require(len(streams)==60)
    for name,items in streams.items():
        require(len(items)==1000)
        free=[]
        for n,item in enumerate(items,1):
            require(type(item)==int and 0<item<=100)
            i=bisect_left(free,item)
            space=100 if i==len(free) else free.pop(i)
            insort(free,space-item)
            if n in (64,200,1000):baseline[name,n]=len(free)
    data={}
    for r in rows('supplement/packing_counts'):
        n=int(r['n']);s=r['stream'];key=r['code_sha'],s,n
        used=int(r['used']);ref=baseline[s,n]
        require(key not in data and int(r['reference'])==ref)
        require(used==-1 or math.ceil(sum(streams[s][:n])/100)<=used<=n)
        other,opened,options=[int(r[k])for k in ('other','opened','options')]
        require(0<=opened<=other<=options<n)
        if not other:require(used in (-1,ref))
        data[key]=(-100. if used<0 else 100.*(ref/used-1),other>0)
    weights={(v['seed'],v['method']):[a[80]for a in v['family']]for v in train['prewrite']}
    seen=set();tested=set();totals=defaultdict(list)
    sensitivity={(int(z['seed']),z['method'],int(z['n'])):z for z in rows('supplement/packing_sensitivity')}
    for r in rows('supplement/packing_transfer_seeds'):
        seed,method,n=int(r['seed']),r['method'],int(r['n'])
        require((seed,method,n)not in tested)
        tested.add((seed,method,n))
        table=groups[('confirm',36,seed,method),'bp']
        block={};measured=Counter();pre=[]
        for pos,impl in table.items():
            aux={f'val_{i+1:02d}':0. for i in range(12)}
            for j,s in enumerate(streams,1):
                key=impl['code_sha'],s,n
                seen.add(key)
                score,changed=data[key]
                aux[f'test_{j:02d}']=score
                if score==-100:label='failure'
                elif score>0:label='fewer'
                elif score<0:label='more'
                else:label='equal'
                measured[label]+=1
                measured['changed']+=int(changed)
                measured['changed_but_tied']+=int(changed and score==0)
                pre.append(score*weights[seed,method][pos[0]-1])
            block[pos]=aux
        full=family_scores(block,range(60))
        alter={pos:{k:(-25 if value==-100 else value) for k,value in entry.items()}for pos,entry in block.items()}
        adjusted=family_scores(alter,range(60))
        t=sensitivity.pop((seed,method,n))
        close(full['failures'],t['missing']);close(full['failed_programs'],t['affected'])
        close(sum(min(a[f'test_{j:02d}']for a in block.values())>-100 for j in range(1,61)),t['complete'])
        for metric in ('set','fixed','gain'):
            close(full[metric],t[metric+'_100'])
            close(adjusted[metric],t[metric+'_25'])
        val={k:full[k]for k in ('set','fixed','gain','held_set','held_gain')}
        val.update({z:measured[z]/540 for z in ('failure','fewer','more','equal','changed','changed_but_tied')})
        val['pre']=sum(pre)/180
        best_per_case=[max(fmean(block[a,j][f'test_{i:02d}']for j in (1,2,3))for a in (1,2,3)) for i in range(1,61)]
        val.update(set_positive=fmean(x>EPS for x in best_per_case),set_zero=fmean(abs(x)<EPS for x in best_per_case))
        for k,x in val.items():close(x,r[k])
        totals[n,method].append(val)
    require(tested==set(itertools.product(seeds,('start','set','transfer','informed'),(64,200,1000))))
    require(set(data)==seen and not sensitivity)
    for r in rows('supplement/packing_transfer_summary'):
        vals=totals.pop((int(r['n']),r['method']))
        require(len(vals)==int(r['seeds'])==len(seeds))
        for k in vals[0]:close(fmean(h[k]for h in vals),r[k])
    require(not totals)
    print(f'Recomputed Best Fit on 180 prefixes and verified {len(tested)*540:,} assigned long-stream outcomes.')

def check_packing(rows,panel,groups):
    # Reconstruct the ordered list of feasible bins, including the last fresh one.
    cases=[v for v in panel if v['family']=='bp']
    require(len(cases)==40 and cases[0]['items'][:2]==[30,16])
    known=groups[('confirm',36,91706,'transfer'),'bp']
    seen=set()
    for v in rows('supplement/packing_example'):
        idx=int(v['case']);a=int(v['slot']);h=int(v['draw'])
        key=(idx,a,h)
        require(key not in seen and 1<=idx<=40 and (a,h) in known)
        seen.add(key)
        case=cases[idx-1]
        require(v['instance']==case['id'] and int(v['seed'])==91706 and v['method']=='transfer')
        require(case['capacity']==100 and v['training_id']==('s02','s14','s15')[a-1])
        actions=list(map(int,v['actions'].split()))
        require(len(actions)==len(case['items']))
        leftover=[];best=[];excess=0;choices=0
        for item,picked in zip(case['items'],actions):
            space=min((z for z in best if z>=item),default=100)
            if space!=100:best.remove(space)
            best.append(space-item)
            possible=[i for i,n in enumerate(leftover)if n>=item]
            require(0<=picked<=len(possible))
            if possible:choices+=1
            if picked<len(possible):leftover[possible[picked]]-=item
            else:
                if possible:excess+=1
                leftover.append(100-item)
        require(min(leftover)>=0 and min(best)>=0)
        for field,res in [('reference',len(best)),('bins',len(leftover)),('opened',excess),('possible',choices)]:
            close(res,v[field])
        score=100*(len(best)/len(leftover)-1)
        close(score,v['score']);close(score,known[a,h][f'test_{idx:02d}'])
    require(len(seen)==360)
    print('Verified all 360 packing action sequences on seed 91706 and the original scores.')

def check_routes(rows,panel,groups):
    routes=[v for v in panel if v['family']=='cvrp']
    by_id={v['id']:i for i,v in enumerate(routes) if v['size']==0 and v['group']=='normal-capacity'}
    require(len(by_id)==10)
    seen=set()
    for record in rows('supplement/switch_routes'):
        i=by_id[record['instance']]
        a,h=int(record['slot']),int(record['draw'])
        s,m,p=int(record['seed']),record['method'],record['problem']
        require((s,m,p)==(91701,'transfer','cvrp')and (i,a,h)not in seen)
        seen.add((i,a,h))
        v=routes[i];coords=v['coordinates'];demand=v['demands'];cap=v['capacity']
        nodes=set(range(1,len(coords)))
        require(len(nodes)==16 and v['depot']==0 and cap==40)
        path=list(map(int,record['tour'].split()))
        require(path[0]==path[-1]==0 and path[1]==int(record['first']) and path.count(0)==int(record['trips'])+1)
        require(sorted(j for j in path if j)==sorted(nodes))
        dist=lambda j,k:math.dist(coords[j],coords[k])
        acc=0.;left=cap
        for j,k in zip(path,path[1:]):
            require(j!=k)
            left=left-demand[k] if k else cap
            require(left>=0)
            acc+=dist(j,k)
        close(acc,record['distance'])
        ref=0.;left=cap;node=0
        while nodes:
            pick=min((j for j in nodes if demand[j]<=left),key=lambda j:(dist(node,j),j),default=0)
            require(pick or node)
            ref+=dist(node,pick);node=pick
            if pick:
                nodes.remove(pick);left-=demand[pick]
            else:left=cap
        ref+=dist(node,0)
        close(ref,record['reference'])
        val=100*(ref/acc-1)
        close(val,record['score'])
        close(val,groups[('confirm',36,s,m),p][a,h][f'test_{i+1:02d}'])
    require(len(seen)==90)
    print('Checked reference and realized distances of 90 CVRP tours from the worked example.')
def check_switches(rows,panel,groups):
    # All nine scores on each case. Compare by sorting individual programs, independently
    # of the research script's per-slot minima. No generated Python is loaded.
    got=set()
    examples={}
    sums=defaultdict(Counter)
    margin_grid=(0,.25,.5,1,2,3,5,10)
    stricter=defaultdict(Counter)
    all_keys={k for k,p in groups if k[0]=='confirm'}
    norm={}
    for entry in rows('supplement/format_control'):
        k=('confirm',36,int(entry['seed']),entry['method'])
        require(k in all_keys and k not in norm)
        raw=[groups[k,'tsp'][a,1]['skill_sha'] for a in range(1,4)]
        require(raw==[entry['raw'+str(a)] for a in range(1,4)])
        ids=[entry['norm'+str(a)]for a in range(1,4)]
        norm[k]=ids
        require(len(set(raw))==int(entry['unique_raw']) and len(set(ids))==int(entry['unique_format']))
        def grades(which):
            tests=[];fixed=[]
            for p in F:
                slots=[[fmean(float(groups[k,p][a,h][f'test_{i+1:02d}'])for h in (1,2,3))for i in range(40)]for a in which]
                tests.append(fmean(map(max,zip(*slots))))
                fixed.append(max(map(fmean,slots)))
            return dict(set=fmean(tests),fixed=fmean(fixed),gain=fmean(tests)-fmean(fixed))
        pools=[[a for a in (1,2,3) if ids[a-1]==q]for q in dict.fromkeys(ids)]
        reduced=[grades(which)for which in itertools.product(*pools)]
        require(len(reduced)==int(entry['n_options']))
        for name,y in grades([1,2,3]).items():
            close(y,entry[name])
            for op,fn in [('min',min),('max',max),('reduced',fmean)]:
                close(fn(val[name]for val in reduced),entry[op+'_'+name])
    require(set(norm)==all_keys)
    for rec in rows('supplement/switch_groups'):
        s=int(rec['seed']);m=rec['method'];p=rec['problem']
        k=('confirm',36,s,m)
        key=k,p,int(rec['size']),rec['setting']
        require(key not in got and k in all_keys)
        got.add(key)
        cases=[v for v in panel if v['family']==p]
        sample=[i for i,v in enumerate(cases)if v['size']==key[2] and v['group']==key[3]]
        require(len(cases)==40 and len(sample)==10)
        block=groups[k,p]
        def solve(table,i):
            vals=sorted([(float(d[f'test_{i+1:02d}']),a)for (a,h),d in table.items()],reverse=True)
            if vals[-1][0]<=-100:return 'x',None
            margin=vals[2][0]-vals[3][0]
            if margin<=EPS or len({a for _,a in vals[:3]})!=1:return '0',None
            return str(vals[0][1]),margin
        w={i:solve(block,i)for i in sample}
        marks=''.join(v[0]for v in w.values())
        require(marks==rec['winners'])
        flags={a for a in marks if a in '123'}
        identities={block[int(a),1]['skill_sha']for a in flags}
        counts=dict(eligible=10-marks.count('x'),unique=sum(marks.count(a)for a in flags),slots=len(flags),
                    texts=len(identities),changed=int(len(flags)>1),distinct_changed=int(len(identities)>1))
        if m in ('transfer','informed'):
            alt='informed' if m=='transfer'else 'transfer'
            other=groups[('confirm',36,s,alt),p]
            common=[i for i in sample if w[i][0]!='x'and solve(other,i)[0]!='x']
            counts.update(shared_eligible=len(common),shared_changed=int(len({w[i][0]for i in common}-{'0'})>=2))
            for threshold in margin_grid:
                winners=[w[i][0] for i in common if w[i][1] is not None and w[i][1]>threshold+EPS]
                strict=int(len(set(winners))>=2)
                stricter[m,s,threshold].update(dict(comparable=int(len(common)>=2),cases=len(common),
                    decisive=len(winners),groups=strict,**{p:strict}))
        counts['format_changed']=int(len({norm[k][int(a)-1]for a in flags})>1)
        for label,val in counts.items():require(int(rec[label])==val)
        if counts['changed']:
            for slot in flags:
                i=next(i for i in sample if w[i][0]==slot)
                examples[key,int(slot)]=(i+1,cases[i]['id'],w[i][1],block)
        for part in ('all',p,'early'if s<91704 else 'later',str(s)):
            bag=sums[m,part]
            bag.update(dict(groups=1,cases=10,changed=counts['changed'],distinct_changed=counts['distinct_changed'],
                            eligible_groups=int(counts['eligible']>=2),eligible=counts['eligible'],decisive=counts['unique'],
                            format_changed=counts['format_changed']))
            if 'shared_eligible'in counts:
                bag.update(dict(shared_eligible=counts['shared_eligible'],shared_changed=counts['shared_changed'],
                                shared_enough=int(counts['shared_eligible']>=2)))
    require(len(got)==12*len(all_keys))
    for rec in rows('supplement/switch_examples'):
        k=('confirm',36,int(rec['seed']),rec['method'])
        idx=(k,rec['problem'],int(rec['size']),rec['setting'])
        i,case,gap,block=examples.pop((idx,int(rec['slot'])))
        require(i==int(rec['case']) and case==rec['instance'])
        close(gap,rec['margin'])
        for (a,h),v in block.items():close(float(v[f'test_{i:02d}']),rec[f's{a}_r{h}'])
    require(not examples)
    for n in ('switch_summary','switch_seeds'):
        for rec in rows('supplement/'+n):
            z=sums.pop((rec['method'],rec['part']))
            for label,val in z.items():require(int(rec[label])==val)
    require(not sums)
    require(len(stricter)==len(margin_grid)*len(all_keys)//4)
    for rec in rows('supplement/switch_margins'):
        key=(rec['method'],int(rec['seed']),float(rec['margin']))
        test=stricter.pop(key)
        for name in ('comparable','cases','decisive','groups',*F):close(test[name],rec[name])
    require(not stricter)
    print(f'Checked all {len(got)} method, seed and instance groups for strict changes of winner.')
def check(read):
    summary=json.loads(read('manifest.json'))
    require(summary['format']=='skill-s-portfolio-outcomes-v1')
    for name,sha in summary['files'].items():
        require(hashlib.sha256(read(name)).hexdigest()==sha,f'integrity failure for {name}')
    def rows(fn):return csv.DictReader(io.StringIO(read(fn+'.csv').decode('utf-8')))
    archive={}
    for obj in rows('implementations'):
        key=obj['id']
        require(key not in archive)
        archive[key]=obj
    used=set()
    def keys(row):
        return row['stage'],int(row['budget']),int(row['seed']),row['method']
    groups=defaultdict(dict)
    for obj in rows('assignments'):
        k=keys(obj);p=obj['problem']
        slot,draw=int(obj['slot']),int(obj['draw'])
        a=archive[obj['id']]
        require(a['problem']==p and p in F)
        require((slot,draw)not in groups[k,p])
        groups[k,p][slot,draw]=a
        used.add(obj['id'])
    require(used==set(archive))
    observed=set()
    per_seed={}
    totals=defaultdict(list)
    for rec in rows('scores'):
        k=keys(rec)
        require(k not in observed)
        observed.add(k)
        measured=[]
        for p in F:
            block=groups[k,p]
            require(len(block)==9)
            for a in range(1,4):
                require(len({block[a,h]['skill_sha'] for h in range(1,4)})==1)
            r=family_scores(block)
            measured.append(r)
            close(r['set'],rec[p+'_set'])
        actual={}
        for name in measured[0]:
            agg=sum if name in ('failed_programs','failures')else fmean
            actual[name]=agg(r[name]for r in measured)
            close(actual[name],rec[name])
        stage,b,s,m=k
        per_seed[k]={**actual,**{f+'_set':v['set'] for f,v in zip(F,measured)}}
        totals[stage,b,m].append(actual)
    require(len(groups)==3*len(observed))
    require(Counter(g[0]for g in observed)==summary['results'])
    if 'supplement/abc_pairs.csv' in summary['files']:
        check_main_pairs(rows,per_seed,summary['results'])
    if 'supplement/regroup.csv' in summary['files']:
        filled=set()
        for answer in rows('supplement/regroup'):
            k=keys(answer)
            require(k in observed and k not in filled)
            filled.add(k)
            results=[regroup_family(groups[k,p])for p in F]
            for name in ('set','fixed','gain'):
                close(fmean(r[name]for r in results),answer['arbitrary_'+name])
        require(filled==observed)
        print('All 36 within-column regroupings checked for each set.')
    if 'supplement/types.csv' in summary['files']:
        relevant={k for k in observed if k[0] in ('abc','confirm')}
        for stage in {k[0] for k in relevant}:
            instances=json.loads(read(stage+'-instances.json'))
            for j,p in enumerate(F):
                cell=[(v['group'],v['size'])for v in instances[40*j:40*j+40]if v['family']==p]
                require(len(set(cell))==4 and cell==cell[:4]*10)
        checked=set()
        for row in rows('supplement/types'):
            k=keys(row);pen=int(row['penalty'])
            require(k in relevant and (k,pen) not in checked and pen in (-100,-25))
            seen=[score_types(groups[k,p],pen)for p in F]
            for label in seen[0]:close(fmean(w[label]for w in seen),row[label])
            checked.add((k,pen))
        require(checked==set(itertools.product(relevant,[-100,-25])))
        print('Instance-type decompositions checked with both failure penalties.')
    if 'supplement/training.json' in summary['files']:
        targets={}
        for stage in summary['results']:
            for row in rows(stage+'-curves'):
                key=stage,int(row['seed']),row['method'],int(row.get('horizon',36)),int(row['budget'])
                require(key not in targets)
                targets[key]=row
        train=json.loads(read('supplement/training.json'))
        check_training(train,targets,groups)
        if 'supplement/use_seeds.csv'in summary['files']:
            measured={(int(row['seed']),row['method']):row for row in rows('supplement/use_seeds')}
            require(len(measured)==48)
            check_use(train,json.loads(read('selection.json')),json.loads(read('confirm-instances.json')),groups,measured)
    if 'supplement/precheck_design.csv' in summary['files']:check_precheck(rows,train,groups)
    if 'supplement/switch_groups.csv' in summary['files']:check_switches(rows,json.loads(read('confirm-instances.json')),groups)
    if 'supplement/switch_routes.csv' in summary['files']:check_routes(rows,json.loads(read('confirm-instances.json')),groups)
    if 'supplement/packing_example.csv' in summary['files']:check_packing(rows,json.loads(read('confirm-instances.json')),groups)
    if 'supplement/packing_counts.csv'in summary['files']:check_streams(rows,json.loads(read('supplement/packing_grid.json')),groups,train)
    for stage in ('abc','confirm'):
        fname='supplement/decisions_'+stage+'.json'
        if fname in summary['files']:check_decisions(stage,rows,json.loads(read(stage+'-instances.json')),json.loads(read(fname)),groups)
    if 'supplement/independent_training.json' in summary['files']:
        check_independent(rows,json.loads(read('supplement/independent_training.json')),json.loads(read('selection.json')),json.loads(read('confirm-instances.json')))
    if 'supplement/independent_robustness.csv'in summary['files']:check_proposal_controls(rows,groups)
    if 'supplement/screen_programs.csv' in summary['files']:check_screen(rows)
    if 'supplement/flow_programs.csv' in summary['files']:check_flow(rows,groups)
    if 'supplement/gate_informed.csv' in summary['files']:check_gates(rows)
    if 'supplement/paired_programs.csv' in summary['files']:check_interleaved(rows)
    for stage in ('dev','confirm'):
        if 'supplement/'+stage+'_rewrite_saved.csv' in summary['files']:
            check_rewrites(rows,groups,stage,summary['chosen'])
    if 'supplement/first_h1.csv' in summary['files']:
        check_first(rows,groups,summary['chosen'])
    if 'supplement/depth_assignments.csv' in summary['files']:
        check_depth(rows,groups,summary['chosen'])
    if 'supplement/depth_choices.json'in summary['files']:
        check_choices(rows,json.loads(read('supplement/depth_choices.json')))
    for k,items in sorted(totals.items()):
        n={'abc':6,'dev':3,'confirm':6}[k[0]]
        require(len(items)==n)
        if k[2] not in ('set','start','opt','informed',summary.get('chosen')):continue
        print('%-7s %3d %-10s %2d '%(*k,n)+' '.join(f'{fmean(v[z]for v in items):7.3f}' for z in ('set','fixed','gain','held_gain')))
    print(f'Passed. {len(observed)} method x budget x seed results, {len(groups)} family results, {len(archive)} unique program records.')
if __name__=='__main__':
    base=Path(sys.argv[1])if len(sys.argv)>1 else Path(__file__).resolve().parent
    print('Study   cap method      n      Set   Fixed    Gain  held G')
    if base.is_dir():check(lambda x:(base/x).read_bytes())
    else:
        with zipfile.ZipFile(base) as z:check(z.read)

