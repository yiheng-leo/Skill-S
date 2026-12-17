"""Exploratory preflight diagnostic. Read only completed training records. Never evaluate an expression."""
import ast,re,hashlib,json
from pathlib import Path
from datetime import datetime
from turnover import HERE,ROOT,read
def inspect_rule(expr,allowed):
    try: t=ast.parse(expr,mode='eval')
    except SyntaxError:return ['syntax']
    permitted=set(allowed.split())|set('abs min max len sum sorted float int round range math'.split())
    names={z.id for z in ast.walk(t) if isinstance(z,ast.Name) and isinstance(z.ctx,ast.Load)}
    bound={z.id for z in ast.walk(t) if isinstance(z,ast.Name) and isinstance(z.ctx,ast.Store)}
    risks=sorted(names-permitted-bound)
    for z in ast.walk(t):
        if isinstance(z,ast.Call) and isinstance(z.func,ast.Name) and z.func.id in ('min','max') and len(z.args)==1 and not any(x.arg=='default' for x in z.keywords):
            comp=z.args[0]
            if isinstance(comp,(ast.GeneratorExp,ast.ListComp,ast.SetComp)) and any(q.ifs for q in comp.generators):
                risks.append('filtered reduction')
    return sorted(set(risks))
def inspect_text(t):
    rank=t.split('k = argmin over F of ')[-1].splitlines()[0].strip()
    away=t.split('key=lambda k: (')[-1].split(', k))\nWith')[0].strip()
    assert rank and away and '\n' not in away
    return dict(next=inspect_rule(rank,'pos k pending d home'),
                away=inspect_rule(away,'current k depot distances capacity_left demands'))
def proposals(seed):
    state=read(ROOT/'neutral-skills'/f'seed-{seed}/state.json')
    assert len(state['members'])==18
    result=[]
    for m in state['members'][3:]:
        issues=inspect_text(m['skill'])
        draws=[read(ROOT/'records'/(tag+'.json')) for tag in m['tags']]
        first=any(r['trials'][f][0]['error'] for r in draws for f in ('tsp','cvrp'))
        failed=any(q<=-100 for r in draws for i,q in enumerate(r['design']) if i%3!=2)
        dead=any(all(q<=-100 for r in draws for q in r['design'][j::3]) for j in range(2))
        result.append(dict(seed=seed,id=m['id'],op=m['operator'],flagged=any(issues.values()),issues=issues,first=first,failed=failed,dead=dead))
    return result
def lock():
    path=HERE/'rule-check-design.json'
    spec={'hash':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'pilot':[301,302,303],'next':[401,402,403],
        'endpoint':'any retained TSP or CVRP implementation error among 2 draws x 28 design instances per family, per proposed skill position',
        'secondary':['first draft has error','both draws fail on all 28 cases of a routing family'],
        'interpretation':'Exploratory. No impact on proposals or selection. Check completed block only, no test instances.'}
    if path.exists():
        prior=read(path)
        assert all(prior[k]==v for k,v in spec.items()),'script changed'
    else:
        spec['localtime']=datetime.now().isoformat(timespec='seconds')
        spec['trained_second_block_at_lock']={q:(len(read(f)['members']) if (f:=ROOT/'neutral-skills'/f'seed-{q}/state.json').is_file() else 0) for q in spec['next']}
        path.write_text(json.dumps(spec,indent=2))
def main():
    assert not inspect_rule('d[pos][k]', 'pos k d')
    assert inspect_rule('min(d[k][x] for x in pending if x != k)', 'pending d k')==['filtered reduction']
    assert not inspect_rule('min((d[k][x] for x in pending if x != k),default=0)', 'pending d k')
    assert inspect_rule('d[pos][k] + left', 'pos k d')==['left']
    lock()
    results={}
    lines=['# 只看 skill 里的公式，能提前发现程序会出错吗？','',
       '在结构化训练中，先检查两段排序公式，完全不运行公式。检查输入名有没有超出提示允许的范围、表达式能否被 Python 解析、是否对过滤后的列表直接取最小或最大值却没有默认值。比如只剩一个城市时，去掉它自己后列表就空了。','',
       '每个候选位置算一次。两种 routing 问题各有两次独立实现。每次写两版代码、用 28 道 design 题保留一版。**主要看最后是否还有任何一次保留的程序出错。** 另外看初稿是否出过错、是否有一个问题两次都全部失败。检查不涉及 bin packing。','',
       '| 训练批次 | 公式检查 | 候选数 | 保留程序出过错 | 初稿出过错 | 有一个问题两次全错 |','|---|---|---:|---:|---:|---:|']
    for start in (301,401):
        group=list(range(start,start+3))
        if not all((ROOT/'neutral-skills'/f'seed-{q}/final.json').exists() for q in group):continue
        data=[m for q in group for m in proposals(q)]
        results[start]=data
        for flag in (True,False):
            subset=[r for r in data if r['flagged']==flag]
            lines.append(f"| {start}–{start+2} | {'有风险' if flag else '未提示'} | {len(subset)} | {sum(r['failed'] for r in subset)} | {sum(r['first'] for r in subset)} | {sum(r['dead'] for r in subset)} |")
    lines+=['','检查规则来自第一批的失败案例。第二批在检查规则固定时已经开始训练，完成整批后才读取其公式和错误结果。这里的每个位置会受前面训练影响，45 个位置不能看成 45 次独立训练。','',
       '误报可能来自条件语句已经保护空列表、自然语言补充了约束、或 agent 自己补好了代码。漏报可能来自公式以外的部分。要证明这个想法真的改善发现方法，应比较有无自动修复两种训练，拒绝和修复都要计入同样的预算，最终测试时不手动改任何成员。','',
       '来源为结构化版每轮的原始 skill 和 design 记录。查看 [判定规则](rule_check.py)、[固定时间和摘要](rule-check-design.json)、[逐个候选的输出](rule-check.json)。本检查只报告数据，没有参与训练。']
    (HERE/'rule-check.json').write_text(json.dumps(results,indent=1))
    (HERE/'rule-check.md').write_text('\n'.join(lines)+'\n')
    print('\n'.join(l for l in lines if l.startswith('|')))
if __name__=='__main__':main()
