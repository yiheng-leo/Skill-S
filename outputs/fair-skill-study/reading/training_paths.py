"""Read accepted training states only, no model or test data. Run python3 -B training_paths.py."""
import json, math, shutil, subprocess, zlib
from collections import Counter
from pathlib import Path
from statistics import fmean, stdev

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
SEEDS=(301,302,303,401,402,403)
ARMS={'neutral-skills':'Skill-S / structured','neutral-native':'SkillOpt / native','free':'Skill-S / free text'}
EPS=1e-10


def read(p):
    return json.loads(p.read_text())


def check(ok,why):
    if not ok:
        raise ValueError(why)


def close(a,b):
    check(abs(a-b)<EPS,f'{a} != {b}')


def envelope(rows):
    return fmean(map(max,zip(*rows,strict=True)))


def team(path,seed):
    state,final=read(path/'state.json'),read(path/'final.json')
    members=state['members']
    check(len(state['history'])==36 and len(members)==18 and len(state['rounds'])==6,'Incomplete batch history')
    check(state['config']['seed']==seed and [r['skill'] for r in members[:3]]==read(ROOT/'neutral-study'/'common.json'),'Unexpected starts')
    # Verify both retained search vectors against physical records, including the free arm's shared starts.
    by_id={m['id']:m for m in members}
    tags=set()
    for i,m in enumerate(members):
        rec=[]
        for j,tag in enumerate(m['tags']):
            step=state['history'][2*i+j]
            check((step['candidate_id'],step['draw'],step['tag'])==(m['id'],j+1,tag),'Candidate out of order')
            if i<3 and j and path.parent.name=='free':
                tag=tag.replace('fair-free/','fair-neutral-skills/',1)
            r=read(ROOT/'records'/(tag+'.json'))
            check(r['skill']==m['skill'] and r['tag']==tag and r['mode']=='sequential','Unmatched record')
            tags.add(tag)
            rec.append(r)
        for split,robust,n in [('design','robust_d',84),('selection','robust_s',36)]:
            pairs=list(zip(rec[0][split],rec[1][split],strict=True))
            check(len(pairs)==n,'Unexpected case count')
            for k,(a,b) in enumerate(pairs):
                close((a+b)/2,m['selection' if split=='selection' else 'design_both'][k])
                close(.375*(a+b)+.25*min(a,b),m[robust][k])
    slots=[]
    for i,r in enumerate(state['rounds']):
        check(state['history'][6*i+5]==r,'Round boundary does not match history')
        chosen=[by_id[k] for k in r['retained']]
        check(len(chosen)==3 and all(m in members[:3*(i+1)] for m in chosen),'Invalid retained set')
        score=envelope([m['selection'] for m in chosen])
        objective=fmean(envelope([m[t] for m in chosen]) for t in ('robust_d','robust_s'))
        close(score,r['selection_mean'])
        close(objective,r['merit'])
        slots.append(dict(slot=6*(i+1),selection=score,criterion=objective,active=r['retained']))
    check([m['id'] for m in final['docs']]==slots[-1]['active'],'Final set mismatch')
    return slots,dict(opportunities=36,unique_draw_records=len(tags),candidate_slots=18,
                      distinct_texts=len(set(m['skill'] for m in members)),
                      operators=dict(Counter(m['operator'] for m in members)))


def native(path,seed):
    stages='initial fast-1 fast-2 fast-3 fast-4 slow-2 fast-5 fast-6 slow-3 fast-7 fast-8 slow-4'.split()
    chains=[]
    actions=Counter()
    tags=set()
    texts=set()
    for j in range(3):
        p=path/f'chain-{j}'
        h=read(p/'history.json')
        config=read(p/'config.json')
        check(config['use_gate'] and config['slow_update_gate_with_selection'] and config['gate_metric']=='soft','Wrong gate')
        fast=read(p/'native'/'history.json')
        check([r['stage'] for r in h]==stages and len(fast)==8,'Incomplete native history')
        check(h[0]['skill']==read(ROOT/'neutral-study'/'common.json')[j],'Native starter changed')
        cached={}
        for fn in (p/'members').glob('*.json'):
            m=read(fn)
            cached[m['tag']]=m
            tags.add(m['tag'])
            texts.add(m['skill'])
        for i,r in enumerate(h):
            m=cached[r['tag']]
            check(len(r['selection'])==36 and r['selection']==m['selection'] and r['skill']==m['skill'],'Native selection mismatch')
            actions[r['action']]+=1
            if not i:
                continue
            retained=r['proposed_tag'] if r['action'].startswith('accept') else h[i-1]['tag']
            check(retained==r['tag'],'Incorrectly treated proposal as incumbent')
            kind,num=r['stage'].split('-')
            event=(fast[int(num)-1] if kind=='fast' else
                   read(p/'native'/'slow_update'/f'epoch_{int(num):02d}'/'slow_result.json'))
            check(r['action']==event.get('action','skip'),'Native action mismatch')
            if kind=='fast':
                close(10000*event['current_score']-100,fmean(r['selection']))
            if r['proposed_tag'] and 'selection_soft' in event:
                close(10000*event['selection_soft']-100,fmean(cached[r['proposed_tag']]['selection']))
        exported=read(p/'final.json')
        check(exported['selection']==h[-1]['selection'] and exported['tag']==h[-1]['tag'],'Native export differs from final accepted record')
        chains.append(h)
    slots=[]
    for i,triple in enumerate(zip(*chains,strict=True)):
        current=[r['selection'] for r in triple]
        slots.append(dict(slot=3*(i+1),stage=stages[i],selection=envelope(current),
                          criterion=fmean(map(fmean,current)),active=[r['tag'] for r in triple]))
    return slots,dict(opportunities=36,unique_draw_records=len(tags),candidate_slots=36,
                      distinct_texts=len(texts),actions=dict(actions))


def trend(path,key):
    scores=[r[key] for r in path]
    best=scores[0]
    last=None
    new=up=down=flat=0
    for i,v in enumerate(scores[1:],1):
        change=v-scores[i-1]
        up+=change>EPS
        down+=change < -EPS
        flat+=abs(change)<=EPS
        if v>best+EPS:
            best,last=v,path[i]['slot']
            new+=1
    end=len(path)-1
    while end>0 and abs(scores[end]-scores[end-1])<=EPS:
        end-=1
    return dict(start=scores[0],end=scores[-1],change=scores[-1]-scores[0],
                peak=best,last_record_slot=last,new_records=new,rises=up,drops=down,ties=flat,
                slots_since_peak=36-(last or path[0]['slot']),
                flat_final_slots=36-path[end]['slot'],last_12_change=scores[-1]-next(r[key] for r in path if r['slot']==24))


def collect():
    result={}
    for arm in ARMS:
        runs={}
        for seed in SEEDS:
            p=ROOT/arm/f'seed-{seed}'
            finals=[p/f'chain-{j}'/'final.json' for j in range(3)] if arm=='neutral-native' else [p/'final.json']
            if not all(q.is_file() for q in finals):
                continue
            path,c=(native if arm=='neutral-native' else team)(p,seed)
            c['retained_changes']=sum(a['active']!=b['active'] for a,b in zip(path,path[1:]))
            runs[seed]=dict(checkpoints=path,counts=c,selection=trend(path,'selection'),criterion=trend(path,'criterion'))
        if not runs:
            continue
        avg=[]
        for rows in zip(*(r['checkpoints'] for r in runs.values()),strict=True):
            avg.append(dict(slot=rows[0]['slot']))
            for key in ('selection','criterion'):
                vals=[r[key] for r in rows]
                avg[-1].update({key:fmean(vals),key+'_min':min(vals),key+'_max':max(vals),
                                 key+'_sd':stdev(vals) if len(vals)>1 else None})
        result[arm]=dict(seeds=list(runs),runs=runs,means=avg,selection=trend(avg,'selection'),criterion=trend(avg,'criterion'))
    check(result,'No complete seeds')
    return result


# Vector graphics in PDF points. Only stdlib. sips is optional for a PNG preview on macOS.
W,H=1180,712
INK='15283D'
GREY='526678'
PALETTE=['146E9E','BF4C20','00866D','845CA7','9A7511','A13F69']


def rgb(hexcode):
    return ' '.join(f'{int(hexcode[i:i+2],16)/255:.3f}' for i in (0,2,4))


def to_pdf(data):
    ops=[]
    def label(x,y,txt,size=11,color=INK,bold=False):
        esc=txt.replace('(','\\(').replace(')','\\)')
        ops.append(f"{rgb(color)} rg BT /F{2 if bold else 1} {size} Tf {x:.1f} {H-y:.1f} Td ({esc}) Tj ET")
    def line(pts,col,width=1,fill=False):
        start=f"{rgb(col)} {'rg' if fill else 'RG'} {width} w"
        route=' '.join(f"{x:.1f} {H-y:.1f} {'l' if i else 'm'}" for i,(x,y) in enumerate(pts))
        ops.append(start+' '+route+(' h f' if fill else ' S'))
    def rectangle(x,y,w,h,c):
        ops.append(f'{rgb(c)} rg {x:.1f} {H-y-h:.1f} {w:.1f} {h:.1f} re f')
    def steps(pts):
        return [point for i,p in enumerate(pts) for point in ([(p[0],pts[i-1][1]),p] if i else [p])]
    def scale(vals):
        lo,hi=min(vals),max(vals)
        span=max(.3,hi-lo)
        axis_step=next(s*10**q for q in range(-2,4) for s in (1,2,2.5,5) if s*10**q>=span/5.5)
        beg=math.floor((lo-.065*span)/axis_step)
        end=math.ceil((hi+.065*span)/axis_step)
        return [axis_step*i for i in range(beg,end+1)]
    rectangle(0,0,W,H,'FFFFFF')
    label(34,36,'How retained skills changed during training',22,bold=True)
    label(35,57,'Each step shows a completed checkpoint. Shading spans observed seeds. Scores use saved training programs only.',11,GREY)
    label(35,83,'Seeds',11,bold=True)
    seeds=sorted({int(s) for d in data.values() for s in d['seeds']})
    for i,seed in enumerate(seeds):
        xx=87+69*i
        line([(xx,79),(xx+18,79)],PALETTE[i],2.5)
        label(xx+23,83,str(seed))
    line([(535,79),(558,79)],INK,2.5)
    label(565,83,'Mean')
    rectangle(620,73,20,11,'DEE8EE')
    label(647,83,'Minimum to maximum')
    details={k:list(data[k]['runs'].items()) if k in data else [] for k in ARMS}
    for i,(arm,title) in enumerate(ARMS.items()):
        xx=74+i*380
        label(xx,116,title,14,bold=True)
        label(xx+253,116,'n = '+str(len(details[arm])),11,GREY)
    for row,key in enumerate(('selection','criterion')):
        top=174+row*264
        label(34,top-28,('A   Current set on 36 selection cases' if not row else
                         'B   Training criteria (different objectives and scales)'),13,bold=True)
        for i,arm in enumerate(ARMS):
            if not details[arm]:
                continue
            x0=74+380*i
            x1=x0+315
            y1=top+167
            related=[a for a in ARMS if not row or (a=='neutral-native')==(arm=='neutral-native')]
            ticks=scale([r[key] for a in related for _,run in details[a] for r in run['checkpoints']])
            y=lambda val:y1-(val-ticks[0])/(ticks[-1]-ticks[0])*(y1-top)
            x=lambda n:x0+(n-3)/33*(x1-x0)
            path=lambda seq,k:[(x(v['slot']),y(v[k])) for v in seq]
            means=data[arm]['means']
            band=steps(path(means,key+'_min'))+steps(path(means,key+'_max'))[::-1]
            line(band,'DEE8EE',fill=True)
            for t in ticks:
                line([(x0,y(t)),(x1,y(t))],'D2DFE7',.6)
                label(x0-32,y(t)+3,f'{t:.2f}',10,GREY)
            for t in (3,6,12,18,24,30,36):
                if t==3 and arm!='neutral-native':
                    continue
                line([(x(t),y1),(x(t),y1+4)],GREY,.7)
                label(x(t)-5,y1+16,str(t),10,GREY)
            for z,(seed,record) in enumerate(details[arm]):
                pts=path(record['checkpoints'],key)
                color=PALETTE[seeds.index(int(seed))]
                line(steps(pts),color,1.35)
                for u,v in pts:
                    rectangle(u-2,v-2,4,4,color)
            line(steps(path(means,key)),INK,2.15)
            d=data[arm][key]
            desc=('Mean set' if not row else ('Mean across chains' if arm=='neutral-native' else 'Mean robust criterion'))
            label(x0,y1+37,f"{desc}    {d['start']:.3f} to {d['end']:.3f}   ({d['change']:+.3f})",11,INK,True)
    label(35,669,'The horizontal axis counts evaluation opportunities, including reuse and skips. Native chains are aligned by update index.',11,GREY)
    label(35,688,'Row A uses the best retained text per case. Skill-S averages two code draws per text. SkillOpt uses one. All curves exclude test scores.',11,GREY)
    stream=zlib.compress(('1 J 1 j\n'+'\n'.join(ops)).encode('ascii'))
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {W} {H}] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>'.encode(),
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>',
        b'<< /Filter /FlateDecode /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream']
    dest=bytearray(b'%PDF-1.4\n')
    offsets=[]
    for i,obj in enumerate(objects,1):
        offsets.append(len(dest))
        dest.extend(f'{i} 0 obj\n'.encode()+obj+b'\nendobj\n')
    pos=len(dest)
    dest.extend(b'xref\n0 7\n0000000000 65535 f \n')
    for loc in offsets:
        dest.extend(f'{loc:010} 00000 n \n'.encode())
    dest.extend(f'trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n{pos}\n%%EOF\n'.encode())
    return dest


def notes(data):
    lines=['# 训练过程中，留下来的三个 skill 有进步吗？','',
           '只看已完成训练的 seed。图 A 和图 B 都不使用最终测试题，曲线显示当时实际保留的版本。黑线是各 seed 的均值，阴影从最低到最高。不同 seed 得分相同时，彩线会重合。','',
           '![三个方法的训练轨迹](training-paths.png)','',
           '## 图 A · 在 36 道 selection 题上，三个 skill 合起来表现怎样？','',
           '每道题由三个 skill 中分数最高的那个代表，再对 36 道题取平均。这里已经看过每道题的分数。Skill-S 每份文字先平均两次独立生成程序的成绩，SkillOpt 每份文字用一次。两种分数受随机波动影响的程度可能不同。','',
           '|方法|已完成的 seed|起点|终点|变化|均线最后一次创新高的位置|最后 12 次机会的变化|',
           '|---|---|---:|---:|---:|---:|---:|']
    for arm,info in data.items():
        t=info['selection']
        lines.append(f"|{ARMS[arm]}|{', '.join(map(str,info['seeds']))}|{t['start']:.3f}|{t['end']:.3f}|{t['change']:+.3f}|{t['last_record_slot'] or '没有'}|{t['last_12_change']:+.3f}|")
    lines+=['','横轴把每次评估机会算作一格，包含复用旧结果和跳过的机会。Skill-S 每批提出 3 份文字，各用 2 次机会，所以从 6 开始，每 6 格才确定一批结果。SkillOpt 有 3 条独立训练链，每条按初始、8 次快速修改、3 次慢速修改的实际顺序记录。这里把三条链的第 k 个记录放在同一位置 3k。横轴无法换算成相同的时间、token 或不同文字数量。','',
           '## 图 B · 训练时依据什么决定留不留？','',
           'Skill-S 先把同一份文字两次成绩的平均值乘 0.75，再加上较低成绩乘 0.25。每题取三个 skill 中最高的调整分。84 道设计题的均分和 36 道 selection 题的均分各占一半。左边限制修改范围，右边允许重写整份文字。','',
           'SkillOpt 的每条链都只看自己在 36 道 selection 题上的均分。图 B 中间是三条链当前均分的平均值，训练时三条链各自决定是否接受修改。图 B 的三幅图只能分别看走势。','']
    if 302 in data.get('neutral-native',{}).get('runs',{}):
        r=data['neutral-native']['runs'][302]
        a,b=r['selection'],r['criterion']
        lines+=[f"例如 SkillOpt 的 seed 302，三条链的平均成绩从 {b['start']:.3f} 提到 {b['end']:.3f}，但放在一起逐题选，起点和终点同为 {a['start']:.3f}。单条更强，不一定能帮其他两条解决更多题。",'']
    lines+=['## 最后两批是否还在变化？','']
    for arm,info in data.items():
        runs=info['runs']
        flat=[str(s) for s,r in runs.items() if r['criterion']['flat_final_slots']>=12]
        end=[str(s) for s,r in runs.items() if r['criterion']['last_record_slot']==36]
        unique=sum(r['counts']['unique_draw_records'] for r in runs.values())
        final_update=("最后一格仍刷新最高分的是 seed "+", ".join(end)) if end else "最后一格没有刷新最高分"
        lines.append(f"- {ARMS[arm]} 的图 B 有 {len(flat)}/{len(runs)} 条曲线在最后 12 格内没有变化。{final_update}。共 {36*len(runs)} 次机会，对应 {unique} 条不同的评估记录。")
    lines+=['','短暂持平只说明这段预算里没有改变分数。要判断换一批新程序后是否保持改进，还需要独立重测。','',
            '原始数值、每个 seed 最后一次创新高的位置和持平长度见 [training-paths.json](training-paths.json)。训练完成后在本目录运行 `python3 -B training_paths.py` 即可更新。']
    return '\n'.join(lines)+'\n'


def main():
    data=collect()
    doc=dict(description='Training only. Arm-specific completed seeds. Synchronized native chains. No holdout or score smoothing.',
             selection='Mean per-case best on 36 selection cases. 2 code draws averaged for Skill-S, 1 per SkillOpt chain.',
             criterion='Skill-S robust set objective, equal design and selection weights. Native mean of three separate selection gates in original units.',
             plateau='flat_final_slots counts slots since final score change. last_record_slot excludes start. Null means no subsequent record. Tolerance 1e-10.',
             sources=['paired_train.py:member, merit, choose, train','native_baseline.py:rollout, run, append',
                      'neutral_train.py:run','free_study.py:SharedStart, job'],
             arms=data)
    (HERE/'training-paths.json').write_text(json.dumps(doc,ensure_ascii=False,allow_nan=False,indent=1)+'\n')
    pdf=HERE/'training-paths.pdf'
    pdf.write_bytes(to_pdf(data))
    if shutil.which('sips'):
        subprocess.run(['sips','-s','format','png',str(pdf),'--out',str(HERE/'training-paths.png')],
                       stdout=subprocess.DEVNULL,check=True)
    (HERE/'training-paths.md').write_text(notes(data))
    for arm,row in data.items():
        print(arm,row['seeds'],f"set {row['selection']['change']:+.4f}, criterion {row['criterion']['change']:+.4f}")


if __name__=='__main__':
    main()
