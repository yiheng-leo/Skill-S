"""Audit full-document outputs and readout use. No generation, repaired text or score replacement."""
from pathlib import Path
from turnover import HERE, ROOT, read, SEEDS,FAMS
from os.path import commonprefix
from collections import Counter
from statistics import fmean
import hashlib,json
def strip(s):
    x=s.strip().splitlines()
    if len(x)>=2 and x[0].startswith('```') and x[-1].strip()=='```':x=x[1:-1]
    return '\n'.join(x).strip()
def inspect(s):
    st=read(ROOT/'free'/f'seed-{s}/state.json')
    finals=st['rounds'][-1]['retained']
    assert len(st['members'])==18 and len(finals)==3
    rows=[]
    for m in st['members'][3:]:
        rec=read(ROOT/'calls/fair-free'/str(s)/m['id']/'propose.json')
        prompt=rec['request']['messages'][-1]['content'];answer=rec['completion']['choices'][0]
        text=strip(answer['message']['content'] or '')
        assert rec['request']['max_tokens']==1150 and (not text or m['skill']==text)
        same=len(commonprefix([text,prompt]))
        rows.append(dict(seed=s,id=m['id'],operator=m['operator'],retained=m['id'] in finals,
         length=answer['finish_reason']=='length',empty=not text,chars=len(text),copied=same,
         prefix100=same>=100,exact=bool(text) and same==len(text),
         feedback='mean best robust score' in text,
         steps=text.count('pending = U.copy()'),sha=hashlib.sha256(text.encode()).hexdigest()))
    return rows
def checkreadout(s,info):
    block=s//100*100+1
    folder=ROOT/'free-study'/f'cohort-{block}'
    data=read(folder/'scores.json')['results']['free'][str(s)]
    final=read(ROOT/'free'/f'seed-{s}/final.json')['docs']
    assert [m['skill'] for m in final]==read(folder/'frozen.json')['docs']['free'][str(s)]
    panel=read(folder/'panel.json')
    byid={r['id']:r for r in info}
    for r in data:
        text=final[r['slot']]['skill']
        for f in FAMS:
            for a in ('1','2'):
                req=read(ROOT/'calls'/r['tag']/'inner'/f/(a+'.json'))['request']
                assert ('Fixed skill:\n'+text) in req['messages'][-1]['content']
    arrays=[[r['scores'] for r in data if r['slot']==i] for i in range(3)]
    assert all(len(x)==3 for x in arrays)
    scored=[[fmean(col) for col in zip(*v,strict=True)] for v in arrays]
    out={}
    for key in ('length','prefix100','exact','feedback'):
        flagged=[i for i,m in enumerate(final) if byid.get(m['id'],{}).get(key)]
        clean=[i for i in range(3) if i not in flagged]
        assert all(len(t)==120 for t in scored)
        val=[max(row) for row in zip(*scored)]
        assert abs(fmean(val)-read(folder/'results.json')['by_seed']['free'][str(s)]['set'])<1e-8
        drop=[v-max(scored[i][j] for i in clean) for j,v in enumerate(val)] if clean else []
        out[key]=dict(slots=flagged,wins=sum(z>1e-8 for z in drop) if clean else None,loss=fmean(drop) if clean else None)
    return out
def main():
    info={s:inspect(s) for s in SEEDS}
    groups={s:checkreadout(s,info[s]) for s in SEEDS}
    allrows=sum(info.values(),[])
    def aggregate(sub):
        return [len(sub)]+[sum(r[k] for r in sub) for k in ['length','prefix100','exact','feedback','empty']]
    lines=['# 全文重写版交出来的是一份完整 skill 吗？','',
       '有一部分文档直接复制了提案任务或带入训练记录。实际测试时这些原文也交给了 agent。即使成绩好，也不能把它说成每个位置都学到了一条简洁的新规则。','',
       '核对 6 次独立训练各 15 个新提案，保留原来的全部分数。检查缓存中的原始回复、训练时保存的文字、冻结文档，以及 324 次测试阶段写程序的请求。','',
       '| 内容 | 数量 | 到输出上限 | 开头照抄至少 100 字符 | 全文都是提示的开头 | 含题组反馈标题 | 空白 |','|---|---:|---:|---:|---:|---:|---:|']
    for title,filterrow in [('全部新提案',lambda r:True),('CS',lambda r:r['operator']=='CS'),('LS',lambda r:r['operator']=='LS'),('最后留下的新提案',lambda r:r['retained'])]:
        lines.append('| '+title+' | '+' | '.join(map(str,aggregate([r for r in allrows if filterrow(r)])))+' |')
    orig=18-sum(r['retained'] for r in allrows)
    lines+=['',f'最终 18 个位置中另有 {orig} 个保留了初始文字。“到输出上限”指服务返回 length，最多 1,150 个输出 token。逐字符比对只比较模型回复与同次外层 user 提示的开头。100 字符是看到案例后设置的描述性标准。题组反馈标题指原提示中 mean best robust score 这段字样。几列有重叠。','',
       '## 结果在多大程度上依赖这些位置？','',
       '下面只做删去位置的敏感性检查。把完整 set 的逐题最高分，与去掉所有到输出上限的成员后逐题重新取最高分比较。每个 seed 有 120 道题，每个成员按三次独立生成先平均。','',
       '| seed | 到上限的位置数 | 删除后会变差的题 | 原分减剩余成员均分 | 全文都是提示开头的位置数 |','|---:|---:|---:|---:|---:|']
    for s,g in groups.items():
        t=g['length']
        n=t['wins'] if t['wins'] is not None else '无成员可比'
        change=f"{t['loss']:+.3f}" if t['loss'] is not None else '无成员可比'
        lines.append(f"| {s} | {len(t['slots'])} | {n} | {change} | {len(g['exact']['slots'])} |")
    lines+=['','去掉成员自然减少了选择机会。这个差值不代表截断本身有益或有害，不能据此比较两个训练方法。复制的是训练期上下文。这里只检查输出格式，不把复制直接解读为使用了测试信息。','',
    '## 下一次怎样公平检验？','',
    '预先规定一份输出只能有一条可执行思路。可以先让模型返回针对父代的局部改动，再由固定程序据此生成一份干净的完整文本。提示回显、截断和解析失败都要记录。若提供重试，必须占用预算。与自由重写对照时，保持原起点、程序生成预算、选择规则不变。重新训练，禁止把本次的坏文本人工整理后再当作模型产物。','',
    '可核对 [逐位置证据](text-integrity.json) 和 [计算脚本](text_integrity.py)。']
    (HERE/'text-integrity.json').write_text(json.dumps(dict(outputs=info,leave_out=groups),indent=1))
    (HERE/'text-integrity.md').write_text('\n'.join(lines)+'\n')
    print('\n'.join(v for v in lines if v.startswith('|')))
if __name__=='__main__':main()
