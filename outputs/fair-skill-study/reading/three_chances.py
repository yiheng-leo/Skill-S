"""Post-hoc third-slot diagnostic on the frozen six-run line and block protocols."""
from third_slot import np,read,policy,scores,ROOT,HERE,FAMILIES,hashval,transform,average
from statistics import fmean
import fcntl, json
def study(folder,first):
    methods=['initial','native','set']
    out={k:{} for k in methods}
    for b in (first,first+100):
        p=folder/f'cohort-{b}'
        raw=read(p/'scores.json');locked=read(p/'frozen.json')
        assert raw['signature']==locked['signature']
        assert [x['family'] for x in read(p/'instances.json')]==[f for f in FAMILIES for _ in range(40)]
        for s in range(b,b+3):
            sp=folder/f'seed-{s}'
            for k in methods:
                labels=locked['docs'][k][str(s)]
                rows=raw['results'][k][str(s)]
                assert all(r['skill_sha']==hashval(labels[r['slot']]) for r in rows)
                table=transform(rows)
                if k=='initial':
                    pool=[read(ROOT/'records'/f'fair-{folder.name.split("-")[0]}-common' /str(s)/'initial'/f'{j}.json') for j in range(3)]
                elif k=='set':pool=read(sp/'set/final.json')['docs']
                else:pool=[read(sp/f'chain-{j}/final.json') for j in range(3)]
                if k=='set':pool=[next(t for t in pool if t['skill']==txt) for txt in labels]
                assert [m['skill'] for m in pool]==labels
                a=np.asarray([t['selection'] for t in pool])
                assert a.shape==(3,36)
                per={}
                for j,f in enumerate(FAMILIES):
                    order=policy(a[:,j::3])
                    per[f]=scores(table[:,:,40*j:40*j+40],order)
                out[k][s]=dict(parts=per,overall=average(list(per.values())))
    return out
def main():
    lines=['# 第三次写程序，换一条 skill 还是重试？','','同样只给三次机会。先用每个问题的 12 道选拔题选个人均分最高的 A，再从另两条中选和 A 配合时得分高的 B，剩下的叫 C。每个问题可以有自己的 A、B、C。','',
    'AAA 就是让 A 单独做三次。ABA 是先让 A、B 各做一次，再给 A 一次机会。ABB 则让 B 重试。ABC 是三条各做一次。每次机会都包括同样的初稿和修改，最后每道题从三份程序的成绩中挑最好。三次生成编号的六种顺序全部轮换，机会始终只有三次。','',
    '这项补充分析看的是如何分配生成机会。主表先对每条 skill 取三次平均，最后挑最高分。两种分数的计算顺序不同。']
    data={}
    for studyname,base,stage in [('forward',501,'逐行改版'),('confirm',701,'整段改版复验')]:
        folder=ROOT/(studyname+'-study')
        data[studyname]=out=study(folder,base)
        lines+=['','## '+stage,'','| 方法 | AAA | ABA | ABB | ABC | ABC 同时赢 ABA 和 ABB 的次数 |','|---|---:|---:|---:|---:|---:|']
        for k,label in [('initial','初始 set'),('native','SkillOpt'),('set','Skill-S')]:
            rows=[v['overall'] for v in out[k].values()]
            avg=average(rows)
            wins=sum(t['ABC']>max(t['AAB'],t['ABB'])+1e-9 for t in rows)
            lines.append('| '+label+' | '+' | '.join(f'{avg[code]:.3f}' for code in ('AAA','AAB','ABB','ABC'))+f' | {wins}/6 |')
        lines+=['','| Skill-S 分问题 | AAA | ABA | ABB | ABC |','|---|---:|---:|---:|---:|']
        for f in FAMILIES:
            avg=average([v['parts'][f] for v in out['set'].values()])
            lines.append('| '+f+' | '+' | '.join(f'{avg[code]:.3f}' for code in ('AAA','AAB','ABB','ABC'))+' |')
    lines+=['','这是在每个方法自己的三条 skill 里进行的比较。ABC 赢表示这个 set 中第三条有用。要证明 Skill-S 会学出更好的第三条，还要检查初始 set 以及 SkillOpt 在相同条件下能否做得一样好。即使 ABC 胜过重试，这个测试也没有实现看到题就知道选哪条 skill 的功能。','',
    '[分析脚本](three_chances.py) · [逐次记录](three-chances.json)']
    (HERE/'three-chances.md').write_text('\n'.join(lines)+'\n')
    (HERE/'three-chances.json').write_text(json.dumps(data,indent=1))
if __name__=='__main__':
    with (ROOT/'locks/cpu').open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_EX)
        main()
