"""Bilingual pages for resource comparisons, static readout audit and interpretation."""
from report_layout import ACCENT, INK, L, R, H
from report_scores import METHODS


def note(doc,text,title='Reading the results',translation='结果解读（续）'):
    size=11
    row=''; width=0.
    def line(sentence):
        if doc.y+size*1.5 > H-54:
            doc.start(title,translation)
        doc.text(L,doc.y,sentence.rstrip(),size,'Text',INK)
        doc.y+=size*1.45
    for token,_,delta in doc.words(text,'Text',size):
        if row and width+delta>R-L:
            line(row);row='';width=0.
        if row or token.strip():
            row+=token;width+=delta
    if row: line(row)
    doc.y+=9



def describe_shortfalls(doc,scored,shortfalls):
    if not shortfalls:
        return
    title='Practice attempts used'; translation='实际提交次数与测试覆盖范围'
    doc.start(title,translation)
    note(doc,'Each independent practice design had room for three scored submissions. The following designs used fewer. '
             'The totals in the evaluation table count the submissions that actually happened.',title,translation)
    groups={'tsp':('TSP',('tsp_id','tsp_ood')), 'cvrp':('CVRP',('cvrp_id','cvrp_ood')),
            'bp':('bin packing',('bp_transfer',))}
    affected={}
    for record in shortfalls:
        rid=record['run'];method=record['method'];name,blocks=groups[record['family']]
        h=record['history'].split('-')[-1];rep=record['replica'].split('-')[-1]
        who=f"{rid.replace('repeat-','Run ')}, {method}, history {h}, {name}, practice design {rep}"
        count=record['submitted']
        if count==0:
            finding='the agent had three opportunities and submitted no program for scoring.'
        else:
            finding=f"the agent submitted {count} of {record['allowance']} available programs for scoring."
        if record['has_valid_program']:
            result='Its best valid submission could count toward a case average whenever the other two designs also scored.'
        else:
            result=f'This practice design supplied no valid program. The history therefore had no test score for {name} in this run.'
            affected[rid,method,name]=blocks
        note(doc,f'{who}. {finding[0].upper()+finding[1:]} {result}',title,translation)
    for (rid,method,name),blocks in affected.items():
        vals=[value for block in blocks for value in scored['profiles'][rid][method][block]]
        covered=sum(v is not None for v in vals)
        note(doc,f"Across the remaining histories in {rid.replace('repeat-','run ')}, {method} produced valid "
                 f"scores on {covered} of {len(vals)} {name} test instances. The original evaluation rules apply. "
                 "The missing design stays missing in the saved results. Every eligible history still competed on each case.",title,translation)
    note(doc,'若一次练习没有生成有效程序，该组就缺少三次结果中的一次。其余组仍可在同一道测试题上竞争。',title,translation)


def append(doc, scored, resources, audit):
    methods=METHODS;ids=scored['run_ids']
    usage=scored['usage']; meta=scored.get('metadata',{})
    protocol=resources['protocol']
    doc.start('Model and computing resources','模型用量与电脑负载')
    model=protocol.get('model') or meta.get('model')
    if model:doc.para(f'Model used by both methods: {model}.')
    caps=protocol.get('token_ceiling_per_arm_per_repeat') or meta.get('token_caps')
    if caps:
        doc.para(f"Each method had the same input-plus-output limit per complete training run: "
                 f"{caps['train']:,} tokens for training and {caps['readout']:,} for fresh designs. "
                 "The gateway allowed up to 5,500 output tokens per response. The native AlgoEvo client "
                 "defaults to 4,096 when it makes a call without requesting a different length.")
    doc.para('The dataset seed fixes the inputs. The Skill-S operator seed fixes parent and operator draws. '
             'AlgoEvo stores a seed label in each episode. API calls did not supply a model sampling seed, '
             'so two fresh searches can produce different programs even with the same label.')
    if resources['has_usage_log']:
        rows=[]
        for p,title in [('train','Source training'),('readout','Fresh design')]:
            for m in methods:
                row=resources['phase_usage'][m][p]
                rows.append([title,m,f"{row.get('calls',0):,}",f"{row.get('input_tokens',0):,}",f"{row.get('output_tokens',0):,}"])
        doc.table(['Phase','Method','Calls','Input tokens','Output tokens'],rows,[120,85,60,115,R-L-380],height=24)
    else:
        fields=[('calls','Model calls'),('input_tokens','Input tokens'),('output_tokens','Output tokens')]
        rows=[]
        for key,label in fields:
            if any(key in usage[rid].get(m,{}) for rid in ids for m in methods):
                vs=[[usage[rid].get(m,{}).get(key) for rid in ids] for m in methods]
                rows.append([label,*[f'{sum(a):,}' if all(type(v) in (int,float) for v in a) else 'Unavailable' for a in vs]])
        if rows: doc.table(['Recorded total','Skill-S','AlgoEvo'],rows,[230,125,R-L-355],height=25)
    host=resources['cpu']
    if host['samples']:
        doc.h2('Mac CPU during the run')
        doc.para(f"Across {host['samples']:,} host samples, median CPU use was {host['median']:.1f}% "
                 f"and the highest recorded sample was {host['peak']:.1f}%. The coordinator samples "
                 "the whole Mac about every 15 seconds. Pauses can leave gaps in the timeline.")
        doc.para('This includes other apps. At most one heuristic evaluator ran at a time across both methods.',10.5)
    doc.para('次数与用量要分开看。两种方法的预算上限相同，实际使用的模型调用次数和词元数可能不同。',11,ACCENT)

    doc.start('What was evaluated','候选程序、选拔用例与诊断查询')
    doc.para('Both methods used the same 16 design instances per source problem and 32 selection instances '
             'per source problem. Fresh designs used 16 practice instances in each of the three problems. '
             'Each full search allowed 720 model-authored training attempts and 270 fresh-design attempts per method.')
    doc.para('For Skill-S, each of 240 source designs is checked on the selection split, giving 7,680 '
             'candidate–instance checks per complete search. AlgoEvo checks one incumbent after each of '
             '60 source episodes, giving 1,920. Both used the same selection cases with different frequencies.')
    if any(resources['recorded_work'][r][m][p] for r in ids for m in methods for p in ('train','readout')):
        count_rows=[]
        keys=[('attempts','Model-authored submissions'),('attempt_case_rows','Instance scores attempted'),
              ('selection_case_rows','Selection instance scores'),('baselines','Fixed baseline evaluations'),('probes','Cached diagnostic queries')]
        for key, desc in keys:
            values=[sum(resources['recorded_work'][r][m][p].get(key,0) for r in ids)
                    for m in methods for p in ('train','readout')]
            count_rows.append([desc,*[f'{v:,}' for v in values]])
        doc.table(['Recorded total','S-S train','S-S fresh','AE train','AE fresh'],count_rows,
                  [198,77,77,77,R-L-429],height=24)
    doc.para('A baseline evaluation measures the fixed starting policy at the beginning of a native episode. '
             'A cached diagnostic query returns scores already seen for that same code. The table counts each '
             'separately. A rejected program can spend a submission without producing instance scores.')
    doc.para('Instance counts describe submitted score rows. Identical programs can reuse cached test results. '
             'The figures on the earlier pages use only the held-out cases.')
    doc.para('“诊断查询”只读取已有分数。它与提交一个新程序运行评估是两件事。',11,ACCENT)

    describe_shortfalls(doc,scored,resources.get('readout_shortfalls', []))
    doc.start('Winning program checks','对获胜候选程序的信息来源复查')
    doc.para('A winning slot can tie with another slot. We read the three final programs behind every winning '
             'slot, including ties, for each run and problem. This review examines the code after scoring.')
    metrics=[('winning_replica_records_checked','Winning design records inspected'),('missing_replica_records','Winning design records unavailable'),
             ('distinct_sources_checked','Distinct source texts inspected'),('distinct_sources_flagged','Distinct source texts flagged'),
             ('search_case_pairs_with_flagged_winner','Run–instance pairs with a flagged winner')]
    doc.table(['Recorded check','Skill-S','AlgoEvo'],[[desc,*[f"{audit['method_totals'][m][key]:,}" for m in methods]]
              for key,desc in metrics],[280,105,R-L-385],height=25)
    evidence=[]
    for m in methods:
        counts=audit['method_totals'][m]['indicator_counts']
        if counts:
            evidence.append(m+' flagged design records by indicator: '+', '.join(f'{key} ({n})' for key,n in sorted(counts.items()))+'.')
    if evidence:
        for item in evidence:note(doc,item)
    else:
        doc.para('The scan recorded no indicators among the available program texts.')
    doc.para('Programs may use ordinary task inputs such as the full routing distance matrix or the current item '
             'and available bin capacities. The scan flags possible use of future packing items, test or reference '
             'metadata, system interfaces, runtime inspection, randomness or external state.')
    doc.para('Review flags can arise from a harmless name, unused import or unreachable code. Static checks also miss '
             'indirect information use. Every original score is retained. The audit JSON lists flagged files, '
             'source-line numbers, winning cases and ties.',10.8)
    doc.para('标记表示这段代码需要人工看一眼。它不能单独证明程序用了不应使用的信息，也不会改变原始分数。',11,ACCENT)

    doc.start('Reading the results','怎样解读结果')
    for item in meta.get('limitations',[]):note(doc,str(item))
    note(doc,'The problem-level range describes how close three percentage gaps are. Each gap is relative to a different '
             'reference policy. Best-fit packing can be harder to improve on than nearest-customer routing, or vice versa. '
             'A flatter profile may partly reflect reference strength. Judge solution quality from the mean gap and the scores in each family.')
    note(doc,f'With {len(ids)} completed training repetition'+('s' if len(ids)>1 else '')+' and one fixed test suite, these figures describe the observed comparison. '
             'The curves alone do not determine whether differences came from skill complementarity, implementation choices or model sampling.')
    note(doc,'各类问题的参照方法强弱可能不同。“更平稳”表示这些相对分数接近；判断得分好坏，还要看平均差距和每类问题的结果。')
