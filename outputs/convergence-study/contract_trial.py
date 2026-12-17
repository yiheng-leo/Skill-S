"""Development-only paired retry: identical first program, design cases and sampling seed."""
import json
import statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shared

ROOT=shared.ROOT
OUT=ROOT/'contract-trial'
OUT.mkdir(exist_ok=True)
rules={
    'tsp':'Return a feasible integer city ID. If only one city remains, return it. If lookahead has no unvisited successor, use the distance back to depot.',
    'cvrp':'Return a feasible integer customer ID or a legal depot return. Cover one remaining feasible customer and exhausted onward choices. If comparing candidates, use the same comparable key types at every step.',
    'bp':'Return one finite numeric score for EVERY candidate including the fresh bin. Higher is better. Do not use infinity, negative infinity or NaN. For example, a large finite penalty such as -1e6 is a valid way to discourage opening a bin. Cover the fresh-only case.'
}
def one(arg):
    slot,f=arg
    tag=f'initial/17/{slot}'
    member=json.loads((ROOT/'records'/(tag+'.json')).read_text())
    first,control=member['trials'][f]
    path=ROOT/'calls'/tag/'inner'/f/'2.json'
    request=json.loads(path.read_text())['request']
    sysmsg,prompt=(x['content'] for x in request['messages'])
    error=first['error']
    actual=shared.scored(first['source'],'design',f)
    case_error=[(c['id'],row['error']) for c,row in zip(shared.CASES['design'][shared.FAMILIES.index(f)::3],actual['raw']) if 'error'in row]
    example=('On '+case_error[0][0]+', your own first draft raised '+case_error[0][1]+'. ' if case_error else '')
    addition='\nContract check before returning: '+example+rules[f]+' Keep code concise, without a long derivation or commentary.'
    treatment=shared.llm(f'contract-check/17/{slot}/inner/{f}/2',prompt+addition,sysmsg,seed=request['seed'],
                         max_tokens=request['max_tokens'],temperature=request['temperature'])
    vals=shared.scored(treatment,'design',f)
    select1=shared.scored(control['source'],'selection',f)
    select2=shared.scored(treatment,'selection',f)
    def view(arr):return dict(mean=statistics.mean(arr),invalid=sum(v==shared.INVALID for v in arr),scores=arr)
    row=dict(slot=slot,family=f,seed=request['seed'],first_error=error,first=view(first['design']),ordinary_design=view(control['design']),
             contract_design=view(vals['scores']),ordinary_select=view(select1['scores']),contract_select=view(select2['scores']),
             added_instruction=addition,contract_errors=[r['error'] for r in vals['raw'] if 'error'in r],source=treatment)
    shared.save(OUT/f'{slot}-{f}.json',row)
    return row

def main():
    starters=json.loads((ROOT/'starters.json').read_text())
    for slot,skill in enumerate(starters):shared.evaluate(f'initial/17/{slot}',skill,'sequential')
    with ThreadPoolExecutor(3) as ex:rows=list(ex.map(one,[(s,f) for s in range(3) for f in shared.FAMILIES]))
    print([(r['slot'],r['family'],r['first_error'],round(r['ordinary_select']['mean'],1),round(r['contract_select']['mean'],1)) for r in rows])
    lines=['# 更具体的接口提醒有没有帮助？','',
    '只看开发种子 17 的三条初始 skill，每条用于三个问题，共九个配对。每个配对都从同一份第一稿出发，用相同的模型、采样种子、温度、输入实例和输出长度上限生成第二稿。普通分支复用原来真实返回的第二稿。另一分支只在原提示末尾增加简短的接口要求；如果第一稿运行失败，还把第一张出错地图的编号和程序报错原文列出来。装箱要给每个可行箱子一个有限分数，路线上要覆盖最后一个客户等边界情况。两分支的基础提示都已包含原先的训练分数或报错。这里比较第二稿本身；正式训练仍允许保留更好的第一稿。','',
    '| 原则号 | 问题 | 第一稿出错实例数 / 8 | 普通第二稿，出错 / 8 | 加提醒，出错 / 8 | 普通第二稿，选择集分 | 加提醒，选择集分 |','|---|---|---:|---:|---:|---:|---:|']
    for r in rows:
        lines.append(f"| {r['slot']+1} | {r['family']} | {r['first']['invalid']} | {r['ordinary_design']['invalid']} | {r['contract_design']['invalid']} | {r['ordinary_select']['mean']:.2f} | {r['contract_select']['mean']:.2f} |")
    for k in ['ordinary_design','contract_design','ordinary_select','contract_select']:
        lines.append(f"\n{k}: 平均 {statistics.mean(r[k]['mean'] for r in rows):+.3f}，失败 {sum(r[k]['invalid'] for r in rows)} 个实例。")
    ordinary=[r['ordinary_select']['mean'] for r in rows];contract=[r['contract_select']['mean'] for r in rows]
    lines+=['',f'选择集上，九个配对中有 {sum(n>o+1e-8 for n,o in zip(contract,ordinary))} 个更高、{sum(abs(n-o)<1e-8 for n,o in zip(contract,ordinary))} 个持平、{sum(n<o-1e-8 for n,o in zip(contract,ordinary))} 个更低。单种子小样本；两种提示都得到了训练反馈。']
    lines+=['','在正式内层里，还会根据设计集的成绩决定是否留下第二稿。以下对两分支都应用同一留优规则后，再比较选择集。','']
    retained=[]
    for r in rows:
        f=r['family'];slot=r['slot'];rec=json.loads((ROOT/'records'/f'initial/17/{slot}.json').read_text())
        t1=rec['trials'][f][0]
        first_selection=statistics.mean(shared.scored(t1['source'],'selection',f)['scores'])
        row=[]
        for arm in ['ordinary','contract']:
            b=r[arm+'_design'];first=r['first']
            keep2=(-b['invalid'],b['mean'])>(-first['invalid'],first['mean'])
            row.append(r[arm+'_select']['mean'] if keep2 else first_selection)
        retained.append(row)
    old_scores,new_scores=zip(*retained)
    print('after retention',statistics.mean(old_scores),statistics.mean(new_scores),sum(b>a+1e-8 for a,b in retained),sum(b<a-1e-8 for a,b in retained))
    lines.append(f'保留后普通反馈均分 {statistics.mean(old_scores):+.3f}，加提醒均分 {statistics.mean(new_scores):+.3f}。九组中，{sum(b>a+1e-8 for a,b in retained)} 组更高、{sum(abs(b-a)<1e-8 for a,b in retained)} 组持平、{sum(b<a-1e-8 for a,b in retained)} 组更低。')
    (OUT/'summary.md').write_text('\n'.join(lines)+'\n')
if __name__=='__main__':main()
