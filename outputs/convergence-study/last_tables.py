"""Add late-phase confirmation, research notes and actual budget totals to the simple report."""
from digest_results import ROOT,load,records,avg,tab,SEEDS,st
def run():
    path=ROOT/'report-zh.md'
    text=path.read_text().split('\n## 5．')[0]
    e=[load(ROOT/'extensions'/f'{s}.json') for s in SEEDS]
    p=['','## 5．继续训练以后','',
       tab(['种子','最后一代','候选数','最好选择分','最后两轮增加'],[[s,len(d['history'])//3-1,len(d['history']),max(r['selection_mean'] for r in d['history'] if r['slot']==2),d['last_two_round_gain']] for s,d in zip(SEEDS,e)]),'',
       '达到事先规定的条件后停下。种子 43 的最后两轮提高约 0.494 分，离 0.5 的界线很近。初始曲线上出现几次持平之后，也曾出现更好的候选，因此只能说在这些轮次里趋于平缓。','',
       '![继续训练和扩大对照预算](extended-search.png)','',
       '## 6．两组都可以从全部旧候选中重新挑三条，会怎样？','',
       '快速版 SkillOpt 可能因为每条单独得分上升而换掉对队友很有帮助的旧 skill。我们把所有已评估文字拿回来，两种方法都按同一份选择集，在所有三条组合里挑分数最高的组合。这里只涉及原版 Skill-S 和快速版 SkillOpt。','']
    p+=[tab(['方法','保留程序的平均分','互补增益','重新写一次的平均分','互补增益'],[[m,*[avg(records(m+'-archive',v),k) for v in ('frozen','fresh') for k in ('mean','complement')]] for m in ('Skill-S','SkillOpt')]),'',
        '## 7．同样的候选机会，用了多少模型调用','',
        '写程序、提出 skill 和 SkillOpt 的反思步骤都会消耗 token。在各方法相同可用 token 的区间内，按已完成的最后一整轮取分。共同的初始评估计入每种方法的独立成本。','',
        '[按实际 token 比较的图](tokens/token-convergence.png) · [按种子分列的预算](tokens/method-seed-tokens.csv)','']
    usage=[__import__('json').loads(l) for l in (ROOT/'usage.jsonl').read_text().splitlines()]
    p+= [f'整个项目合计获得 {len(usage):,} 次有用量记录的模型返回，共 {sum(r["input_tokens"] for r in usage):,} 输入 tokens、{sum(r["output_tokens"] for r in usage):,} 输出 tokens。包括开发试验、各对照、超出 21 个位置的追加训练和重新生成程序的核查。','']
    path.write_text(text+'\n'+'\n'.join(p))
if __name__=='__main__':run()
