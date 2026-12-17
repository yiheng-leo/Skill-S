"""Add practical conclusions and secondary results using the frozen outputs."""
from pathlib import Path
import json,statistics as st
from itertools import accumulate
from summarize import tab
R=Path(__file__).resolve().parent
L=lambda p:json.loads((R/p).read_text())
def run():
    curves=L('curves.json')
    report=R/'results.md'
    content=report.read_text().split('\n## 五、')[0]
    supplement=L('readout/opt-full-42-comparison.json')
    extra=['','## 五、更接近论文设置的 SkillOpt','',
    '先用种子 42 检查完整配置，之后用另外两个种子复核。微软原生训练器在这个配置下还会利用之前拒绝过的修改、跨轮次的经验和经过验证的慢更新。在相同的 21 个候选位置，以及它完整走完的 27 个位置，各冻结一组再测试。本表单列种子 42；三个种子的汇总见中文主报告。','']
    table=[]
    for label,d in [('Skill-S，21',L('readout/Skill-S-42.json')),('SkillOpt 快速，21',L('readout/SkillOpt-42.json')),('SkillOpt 完整配置，21',supplement['21']),('SkillOpt 完整配置，27',supplement['27'])]:
        table.append([label,d['frozen']['mean'],d['frozen']['complement'],d['fresh']['mean'],d['fresh']['complement']])
    extra.extend([tab(['方法和候选位置','保留程序平均分','互补增益','重新写程序平均分','互补增益'],table),'','## 六、开发过程中试过的改法',''])
    variant=[]
    for seed in (17,18):
        for config in ['sequential','restart','sequential-tracefeedback']:
            path=R/'skills'/f'{seed}-{config}.json'
            if not path.exists():continue
            hist=json.loads(path.read_text())['history']
            if len(hist)<9:continue
            vals=[r['selection_mean'] for r in hist[2:9:3]]
            variant.append([seed,config,*vals])
    extra +=[tab(['种子','设置','初始 3 条','评估到第 6 条','评估到第 9 条'],variant),'',
    'sequential 用第一稿的成绩指导第二稿；restart 两稿独立从头写。tracefeedback 在改 skill 时给出具体题型、规模、成绩及程序片段，并要求举一个会改变选择的例子。开发数据可用来决定下一轮值得试什么。','',
    '[生成程序时增加接口提醒的配对试验](contract-trial/summary.md)','',
    '## 七、实际保留了哪几条 skill','',
    '下面是 Skill-S 种子 42 在选择集挑出的实际文字。三段各自指导全部三类问题。','']
    frozen=L('frozen.json')
    docs=frozen['Skill-S']['42']['docs']
    for i,x in enumerate(docs,1):extra += [f'**Skill {i}**','',x['skill'],'']
    report.write_text(content+'\n'+'\n'.join(extra)+'\n')
if __name__=='__main__':run()
