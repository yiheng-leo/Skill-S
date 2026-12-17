"""Offline progress snapshot from existing logs. No background service or request."""
import time,shutil,json
from pathlib import Path
from collections import Counter
from monitor import get,lines,HERE,fresh_counts
def partial(d,b):
    info=[]
    p=d/'opt'/f'b{b}'
    if p.exists() and not (d/'exports'/f'opt-{b}.json').exists():
        n=sum(len(get(p/str(j)/'native/history.json',[]))for j in range(3))
        info.append('SkillOpt '+str(n)+'/'+str(2*b//3)+' 步')
    for k,name in [('set','Skill-S'),('wide','P6'),('random','独立')]:
        if (d/'exports'/f'{k}-{b}.json').exists() or (k=='set' and int(d.name[-5:])<=91503 and b<=72):continue
        z=get(d/k/'state.json')
        if not z:continue
        count=len(z['members'])
        prev={36:-1,72:18,144:36}[b]
        if prev<count<=b//2:info.append(name+' '+str(count)+'/'+str(b//2)+' 条')
    return '，'.join(info)
def _status():
    if shutil.disk_usage(HERE).free/2**30<40.25:raise SystemExit('Storage threshold')
    blocks=[36,72,144]
    seeds=[91501,91502,91503,91601,91602,91603]
    counts=Counter();info={}
    def load_seed(s):
        d=HERE/f'seed-{s}'
        e=d/'exports'
        n=0
        for row in lines(d/'usage.jsonl'):
            counts[row['arm'].split('/')[-1]]+=row['input_tokens']+row['output_tokens']
            counts['calls']+=1
            n+=1
        data=[]
        # Existing training outputs that have been checked against the design fingerprints can be counted.
        for b in blocks:
            v=0
            for k in ['set','opt','wide','random']:
                if (e/f'{k}-{b}.json').is_file()or (s<=91503 and k in ('set','opt')and b<=72):v+=1
            done=(d/'test'/f'b{b}.json').is_file()
            counts['train',b]+=v
            counts['test',b]+=int(done)
            if done:status='已测完'
            elif (d/'locked'/f'b{b}.json').is_file():
                i,j,draws=fresh_counts(d,d/'locked'/f'b{b}.json')
                status=f'生成 {i}/{draws}，打分 {j}/{draws}'
            elif v==4:status='已训练，等测试'
            else:
                details=partial(d,b)
                status=f'{v}/4 已训练' + ('，'+details if details else '')
            data.append(status)
        return '| '+str(s)+' | '+' | '.join(data)+f' | {n:,} |'
    results=[load_seed(s)for s in seeds]
    n=sum(counts['test',b] for b in blocks)
    now=time.strftime('%Y-%m-%d %H:%M:%S %Z')
    msg=['# Skill-S  /  A · B · C','',f'最近核对时间为 {now}。这是最近一次检查保存的进度，重新打开可查看更新。','',
        f"本轮已收到 **{counts['calls']:,}** 次 CityU 成功回复，记录训练 {counts['train']:,} tokens、测试 {counts['readout']:,} tokens。Mac 还剩 {shutil.disk_usage(HERE).free/2**30:.1f} GiB。这里不重复计算历史记录。",
        '',f'**{n} / 18** 个 seed × budget 组合已完成全部新题对比。每一格要先备齐 4 组训练结果，再用固定的 120 道新题进行统一测试。',
        '', ' | '.join(f"**{b} 次预算** 训练 {counts['train',b]}/24，新代码测试 {counts['test',b]}/6"for b in blocks),'',
        '| Seed | 36 次机会 | 72 次机会 | 144 次机会 | 本轮成功调用 |',
        '|---|---|---|---|---:|',*results,'',
        '每格里的 4 组是 Skill-S、SkillOpt、保留 6 个成员的 Skill-S 和独立生成候选的对照。最终都只交 3 条 skill。91501 至 91503 复用已核实的较短训练记录，91601 至 91603 是新增 seeds。','',
        '- **A** 看 36 次机会下，Skill-S 和 SkillOpt 谁的 Set score 与 Gain 更高。',
        '- **B** 扩到 72、144 次，比较不同 population，并单独核对 tokens。',
        '- **C** 固定候选池比较两种选法，再检查独立生成候选和重复同一条 skill 的结果。','',
        '表中的步数是三条 SkillOpt chains 合计的 fast steps。每步还可能包含反思和修改。条数指累计尝试的 Skill-S 候选，包括重复文字。生成和打分按这组对照要用的独立实现计数，包含复用。',
        '每次完整 evaluation 包含三个问题各两版代码。成功调用数还包含优化 skill 用的请求，所以不等于 skill 评估次数。','']
    dest=HERE/'tables'/'STATUS.md'
    temp=dest.with_suffix('.writing');temp.write_text('\n'.join(msg));temp.replace(dest)
    print(now,counts['calls'],'API responses,',n,'complete, training exports at each cap', [counts['train',b]for b in blocks])
if __name__=='__main__':_status()
