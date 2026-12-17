"""Create a small verifiable numerical archive. Keep raw code, prompts and credentials private."""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):os.environ[k]='1'
from pathlib import Path
from collections import Counter
import io,json,sys,hashlib,csv,zipfile,shutil
import pattern
from trial import HERE,c,read,env,home
import check_scores as independent
F=independent.F
OUT=HERE.parents[3]/'output'/'Skill-S-evidence.zip'
def sha(b):return hashlib.sha256(b).hexdigest()
def encode(o):return (json.dumps(o,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
def csvfile(items):
    assert len(items)
    g=io.StringIO(newline='')
    w=csv.DictWriter(g,fieldnames=items[0].keys(),lineterminator='\n')
    w.writeheader()
    w.writerows(items)
    return g.getvalue().encode()
def rows(path):return list(csv.DictReader(path.open()))
def safe_cases(cases):
    allow=('family','id','seed','group','size','distribution','capacity','coordinates','depot','demands','shape','scale','items')
    return [{k:y[k]for k in allow if k in y}for y in cases]
def decision_log(stage):
    """Export only numerical decisions. Never execute a missing implementation."""
    import behavior as beh
    selected={r['method']for r in rows(HERE/'tables'/f'behavior_{stage}_summary.csv')}
    result={f:{}for f in F}
    h=c.sha(HERE/'behavior.py')
    for s,b,m,x,docs,paths,cases in pattern.generate(stage):
        if b!=36 or m not in selected:continue
        for path in (p for block in paths for p in block):
            item=read(path)
            for f,src in item['sources'].items():
                key=sha(encode(src))
                if key in result[f]:continue
                slices=[v for v in cases if v['family']==f]
                tag=env.digest([beh.HARNESS,stage,f,slices,src,h])
                cache=read(beh.root/'cache'/(tag+'.json'))
                assert cache['key']==tag and len(cache['rows'])==len(slices)==40
                assert all(r is None or all(type(z)==int and 0<=z<=100 for z in r)for r in cache['rows'])
                result[f][key]=cache['rows']
    return result
def add_long_packing(put):
    import gzip
    import packtransfer
    # Keep one sequence of counts per saved source, with the same hash as
    # implementations.csv. The compact inputs reconstruct all three lengths.
    cases=packtransfer.panel()
    grid={s:x['items'] for s,x,_ in cases}
    assert len(grid)==60 and all(len(v)==1000 for v in grid.values())
    put('supplement/packing_grid.json',encode(grid))
    codes={}
    for s in packtransfer.t.CONF:
        refs=read(home(s)/'end.json')['refs']
        for method in packtransfer.t.plan(s):
            for i,block in enumerate(refs[method]):
                for j,tag in enumerate(block):
                    src=read(packtransfer.t.record(s,tag))['sources']['bp']
                    codes[s,method,i+1,j+1]=(env.digest(src)[:16],sha(encode(src)))
    assert len(codes)==216
    data={}
    with gzip.open(HERE/'tables/packing_transfer_programs.csv.gz','rt') as handle:
        for u in csv.DictReader(handle):
            short,full=codes[int(u['seed']),u['method'],int(u['slot']),int(u['draw'])]
            assert u['source']==short
            key=(full,u['stream'],int(u['n']))
            val={k:int(u[k])for k in ('reference','used','other','options','opened')}
            assert data.setdefault(key,dict(code_sha=full,stream=key[1],n=key[2],**val))==dict(code_sha=full,stream=key[1],n=key[2],**val)
    assert len(data)==len(set(codes.values()))*180
    put('supplement/packing_counts.csv',csvfile(list(data.values())))

def add_flow(put):
    from trial import CONF
    programs=[]
    for seed in CONF:
        folder=HERE/'flow'/str(seed)
        frozen=read(home(seed)/'frozen.json')['docs']
        refs=read(folder/'done.json')['refs']
        assert set(refs)=={'start','set','informed','transfer'}
        for m,grid in refs.items():
            for slot,draws in enumerate(grid,1):
                for draw,tag in enumerate(draws,1):
                    imp=read(folder/(tag+'.json'))
                    y=read(folder/'cases'/(env.digest(tag)+'.json'))
                    assert imp['tag']==tag==y['tag'] and y['stamp']==env.digest(imp)
                    assert imp['skill']==frozen[m][slot-1]
                    assert len(y['scores'])==30 and len(y['selection'])==12
                    programs.append(dict(seed=seed,method=m,slot=slot,draw=draw,
                        skill_sha=sha(imp['skill'].encode()),code_sha=sha(encode(imp['sources']['flow'])),
                        **{f'val_{k+1:02d}':v for k,v in enumerate(y['selection'])},
                        **{f'test_{k+1:02d}':v for k,v in enumerate(y['scores'])}))
    assert len(programs)==216
    put('supplement/flow_programs.csv',csvfile(programs))

def add_depth(put):
    import depth_study as dep
    import verify_depth
    put('supplement/depth_choices.json',encode(verify_depth.verify()))
    assignments=[];unique={}
    for s in dep.CONF:
        a=read(dep.root(s)/'done.json')
        assert a['seed']==s and a['panel']==env.digest(dep.t.panel(s))
        assert a['refs']==dep.program_plan(s,dep.exports(s))[0]
        for m,train,opps,n in dep.DESIGN:
            for i,block in enumerate(a['refs'][m],1):
                for j,tag in enumerate(block,1):
                    sol=read(dep.bundle(s,tag,n))
                    score=read(dep.scored(s,tag,n))
                    assert (tag,n,env.digest(sol))==(score['tag'],score['k'],score['stamp'])
                    for f,problem in enumerate(F):
                        key=sha(encode([s,tag,problem,n]))[:24]
                        assignments.append(dict(seed=s,method=m,problem=problem,slot=i,draw=j,id=key))
                        picks=sol['trials'][problem]
                        v=dict(id=key,problem=problem,skill_sha=sha(sol['skill'].encode()),code_sha=sha(encode(sol['sources'][problem])),
                               prefix_sha=sha(encode(picks[:2])),selected=int(sol['selected'][problem]),drafts=n,
                               **{f'val_{k+1:02d}':q for k,q in enumerate(sol['selection'][f::3])},
                               **{f'test_{k+1:02d}':q for k,q in enumerate(score['scores'][f*40:f*40+40])})
                        assert unique.setdefault(key,v)==v
    assert len(assignments)==810
    put('supplement/depth_assignments.csv',csvfile(assignments))
    put('supplement/depth_implementations.csv',csvfile(list(unique.values())))

def build(stages,check=False):
    files={}
    def put(name,data):
        if name in files:assert files[name]==data
        files[name]=data
    def load(phase,table):
        p=c.HERE/'tables'/f'{table}.csv'if phase=='abc'else HERE/'tables'/f'{phase}_{table}.csv'
        return rows(p)
    record={};allocation=[];expected=[]
    put('check_scores.py',(HERE/'check_scores.py').read_bytes())
    put('design.json',encode(safe_cases(env.CASES['design'])))
    put('selection.json',encode(safe_cases(env.CASES['selection'])))
    for stage in stages:
        details=load(stage,'scores' if stage=='abc' else 'seeds')
        fam=load(stage,'family' if stage=='abc' else 'families')
        fieldset=['set','fixed','gain','held_set','held_fixed','held_gain','blind','failed_programs','failures']
        lookup={(int(v['seed']),int(v.get('budget',36)),v['method']):v for v in details}
        by={(int(v['seed']),int(v.get('budget',36)),v['method'],v['problem']):v for v in fam}
        for s,b,m,x,docs,paths,cases in pattern.generate(stage):
            if check and stage=='abc' and b>72:continue
            put(stage+'-instances.json',encode(safe_cases(cases)))
            key=dict(stage=stage,budget=b,seed=s,method=m)
            result=lookup[(s,b,m)]
            expected.append({**key,**{k:result[k]for k in fieldset},**{f+'_set':by[s,b,m,f]['set']for f in F}})
            assert x.shape==(3,3,120)and len(paths)==3
            for i,g in enumerate(paths):
                for j,path in enumerate(g):
                    rec=read(path)
                    assert rec['skill']==docs[i]
                    for k,f in enumerate(F):
                        val=rec['selection'][k::3]
                        scores=x[i,j,k*40:k*40+40]
                        assert len(val)==12 and len(scores)==40
                        code=rec['sources'][f]
                        assert code is None or isinstance(code,str)
                        h=sha(encode([stage,s,rec['tag'],f]))[:24]
                        observation=dict(id=h,skill_sha=sha(rec['skill'].encode()),code_sha=sha(encode(code)),problem=f,
                            **{f'val_{q+1:02d}':v for q,v in enumerate(val)},**{f'test_{q+1:02d}':v for q,v in enumerate(scores)})
                        if h in record:assert record[h]==observation
                        else:record[h]=observation
                        allocation.append(dict(**key,problem=f,slot=i+1,draw=j+1,id=h))
        money=load(stage,'resources') if stage=='abc'else details
        fields=['seed','method']+(['budget','allocated']if stage=='abc'else['opportunities'])+['train_draws','train_texts','train_calls','train_tokens','test_calls','test_tokens','tokens']
        put(stage+'-costs.csv',csvfile([{k:r[k]for k in fields}for r in money if not (check and stage=='abc'and int(r['budget'])>72)]))
        if stage=='abc':
            pts=load(stage,'paths')
            put('abc-curves.csv',csvfile([{k:z for k,z in r.items()if k!='retained_keys'}for r in pts]))
        else:
            pts=load(stage,'trajectory')
            fields=['seed','method','budget','set','fixed','gain']
            put(stage+'-curves.csv',csvfile([{k:r[k]for k in fields}for r in pts]))
    put('implementations.csv',csvfile(list(record.values())))
    put('assignments.csv',csvfile(allocation))
    put('scores.csv',csvfile(expected))
    answer=read(HERE/'choice.json')['method']if 'confirm'in stages else None
    totals=Counter(z['stage']for z in expected)
    assert totals.get('abc')==(120 if check else 180)
    if 'confirm'in stages:assert totals['dev']==18 and totals['confirm']==48
    overview=(HERE/'outcome-guide.md').read_text()
    if 'confirm'in stages:
        overview=overview.replace('## Read one example by hand',"""## Start with the follow-up

For the main comparison on pages 1 and 4, open scores.csv and filter stage to confirm, budget to 36 and method to transfer or informed. Pair the two methods by seed before averaging the differences. Confirmation used 91701 to 91706. Development used 91501 to 91503. Supplementary checks belong to separate comparisons.

| Report pages | What to open |
| --- | --- |
| 1–4 | scores.csv and supplement/confirm_pairs.csv give the primary paired outcome. |
| 5–8 | supplement/use_seeds.csv, confirm-curves.csv, confirm-costs.csv and supplement/switch_routes.csv cover preselection, progress, cost and the maps. |
| 9–12 | Inside supplement, look for published_packing, rules, context, allocation, screen and precheck. |
| 13–16 | Inside supplement, look for flow, token, metering, regroup, behavior and packing_transfer. |
| 17 | Inside supplement, independent_seeds.csv holds per-seed results. independent_contrasts.csv gives independent minus each comparator. Use penalty −100 for the main scoring rule. |
| 18–19 | Inside supplement, depth and first compare the number of program drafts. A depth key of 4-36-2 means four training drafts per search, 36 training opportunities and two test drafts. |

The independent proposal control kept the same set size and candidate selection. Its writer saw the starting instruction and common guidance every time. It did not see previous proposals, their programs or their scores. The control was specified before confirmation. The extra robustness calculations for this control were added after the six results were available. Interpret them as exploratory. For actual new model responses use supplement/metering.csv. The A/B/C and follow-up cohorts are separate.

## Read one example by hand""")
    if not check:
        from portable_training import export
        payload=export(stages)
        put('supplement/training.json',encode(payload))
        put('abc-progress-instances.json',encode(safe_cases(c.panel(1))))
        put('supplement/abc_pairs.csv',csvfile(load('abc','paired')))
        if 'dev'in stages:put('supplement/dev_pairs.csv',csvfile(load('dev','pairs')))
        overview+=("""

## Training curves and selection

The verifier also checks the training points in each curves file. A/B/C uses 684 observations of the retained trio at different training checkpoints. These are successive observations within runs. The separate progress panel uses fresh cases and exactly the same programs. For SkillOpt, read the horizon column as the length of the planned training path. The checkpoint at 36 along a planned 144-opportunity run can differ from a separate 36-opportunity run.

The pairs files record first minus second. The verifier checks the paired differences across the full study cohort for the main scores. It recomputes the win counts, two-sided t intervals and all sign flips over paired training seeds. The shared cases remain fixed for these estimates. The additional diagnostic crossed intervals include case resampling and are separate.

In supplement/training.json each curves row holds the stage, seed, method, horizon, budget and three lists of record IDs. Each ID maps to the numerical results from one implementation search for all three problems. Design and selection scores alternate TSP, CVRP and bin packing. Progress scores use blocks of 40. The text hash links a training result to the corresponding skill used in new tests. A training point uses the retained trio at that step, without taking a running maximum.

For the follow-up, choices records the stage, seed, variant, generation, three proposals, retained IDs and training merit. The three proposals in generation 0 form the initial set. Each later generation adds three to the retained three. Candidate IDs are local to one method and one seed. Enumerate trios of distinct texts, using the earliest occurrence of each. When fewer than three are distinct, rank the available distinct members and fill empty positions from the remaining slots in order. First minimize the number of members with any design failure. Then maximize training merit. The trainer breaks exact ties by the average individual value, then combination order. The portable verifier checks optimal merit up to rounding and the exported order of all retained positions.

Training merit averages two tests with equal weights. Both average the design and selection means equally. In the first test, give 75% weight to a skill's two-implementation mean and 25% to its lower score on each instance, then use the best slot on each instance. The second picks a slot with one implementation and scores it with the other. It averages every assignment of the two implementations per slot, and all tied winners. The final test Set, Fixed and Gain use the separate three-draw rule above. In the follow-up rewrite tables, n counts implementations per slot. The development stage uses three seeds and the confirmation stage uses six.
""")
    if 'confirm'in stages:overview+='\nThe choice made before the confirmation stage was **'+answer+'**.\n'
    if 'confirm'in stages:
        overview+=("""
The prewrite records in supplement/training.json contain the 36 selection scores of each slot's first training implementation and the two policies recorded before writing new code. Repeating the starter has no prior observations and uses equal weights. The checker rebuilds both policies from visible instance features. It also recomputes all 27 combinations for supplement/use_seeds.csv. The family policy uses the best validation average. Near weights the family average and the mean on the three closest validation instances equally. In routes, distances use log node count and nearest-neighbor distance relative to average point distance, scaled by the square root of node count. CVRP adds mean demand per customer divided by capacity. Each feature is scaled by its validation standard deviation. Packing has no access to future items. It uses family alone. Usable runs all three routes and returns the shortest feasible one, while choosing a single packing program by validation score. Oracle permits selecting a packing program in hindsight.
""")
    controls={}
    for v in expected:
        key=(v['stage'],int(v['budget']),int(v['seed']),v['method'])
        controls[key]={k:v[k]for k in ('stage','budget','seed','method')}
    for stage in stages:
        for value in rows(HERE/'tables'/('regroup_'+stage+'_seeds.csv')):
            k=(stage,int(value['budget']),int(value['seed']),value['method'])
            if k not in controls or value['problem']!='all'or int(value['penalty'])!=-100:continue
            if value['metric']in ('set','fixed','gain'):
                controls[k]['arbitrary_'+value['metric']]=value['arbitrary']
    assert all(len(q)==7 for q in controls.values())
    put('supplement/regroup.csv',csvfile(list(controls.values())))
    overview+='\nThe standard-library checker also tries all 36 groupings within each 3 by 3 block, preserving implementation columns, and recomputes the arbitrary grouping scores in supplement/regroup.csv.\n'
    types=[]
    for stage in stages:
        if stage=='dev':continue
        block=rows(HERE/'tables'/('sensitivity_'+stage+'_seeds.csv'))
        types.extend(w for w in block if (stage,int(w['budget']),int(w['seed']),w['method'])in controls)
        for kind in ['summary','pairs']:
            values=rows(HERE/'tables'/('sensitivity_'+stage+'_'+kind+'.csv'))
            put('supplement/types_'+stage+'_'+kind+'.csv',csvfile([r for r in values if not check or int(r['budget'])<=72]))
    put('supplement/types.csv',csvfile(types))
    overview+=('\nFor each budget and seed in A/B/C and confirmation, supplement/types.csv allows one choice per type (problem, distribution and size). '
      'Within equals Set minus this Grouped score. Between equals Grouped minus Fixed. The held columns choose on two implementations and score the third, rotating all three. '
      'The verifier recomputes the decompositions with the original −100 failure score and a diagnostic −25. '
      'The paired tables include one-seed omissions and 10,000 resamples of common cases and seed pairs for the three main scores.\n')
    if 'confirm'in stages:
        # Whitelist summary files. Provider requests and model code are never included.
        import meter
        metering=meter.audit(True)
        put('supplement/metering.csv',csvfile(metering))
        overview+='\nThe metering file aggregates new provider receipts only. A request that needed several connection attempts has one recorded response. Events before that response have no token receipt. Total billing by the service during disconnected attempts is unknown. No rejected or interrupted candidate is replaced merely because of its score.\n'
        add_depth(put)
        overview+="""
### Draft selection in the depth comparison

The original audit stopped on one of 1,998 choices because the verifier used statistics.fmean while the evaluator used statistics.mean. On TSP with seed 91706, training draw 024, the original evaluator chose H3 (11.075147623345554) over H2 (11.075147623345552). The auditor rounded the two to the same value. The largest case-level difference between these two drafts was about 2.13e−14. The original analysis file and training manifest remain intact. The separate verification reruns the original audit with exact summation and a single rounding for the 28 design scores. The 40-case test means use the original aggregation. No training decision or observation was changed.

The file depth_choices.json gives the 28 design scores for every draft in the comparison. The portable checker uses exact rational arithmetic, minimizes failures, maximizes the rounded mean and resolves exact ties in favor of the earlier draft. It matches the chosen test code fingerprints to depth_implementations.csv. Identical program requests may appear in more than one comparison, and these records do not count as independent training seeds.
"""
        add_flow(put)
        add_long_packing(put)
        for phase in ('abc','confirm'):
            put('supplement/decisions_'+phase+'.json',encode(decision_log(phase)))
        overview+="""
The decisions_abc and decisions_confirm files group the reference-state probe by problem and program hash. Each program has 40 rows in the original order. Each row holds choices made at the reference policy's states with at least two distinct legal outcomes. A missing row marks an implementation that failed on that case. Values are node indices for routes, or the remaining capacity of the chosen bin before the item is placed. The portable checker reconstructs the reference states, checks legality and recomputes all disagreement rates, availability and failure bounds. These decisions describe what the program suggested. The reference still determined the next state at every step.
"""
        overview+='\nThe packing grid has 60 sequences of 1,000 items with capacity 100. Use prefixes of length 64, 200 and 1,000. The checker independently recomputes Best Fit on all prefixes, matches packing_counts.csv to original program hashes and uses the training-only choices from training.json. It recalculates the scores and success rates. For these long sequences the archive gives counts, not the generated code or individual actions. A used count of -1 marks failure.\n'
        from independent_export import collect
        train_i,program_i,pre_i=collect(range(91701,91707))
        verified=rows(HERE/'tables'/'independent_retrieval.csv')
        assert len(verified)==len(pre_i)==6
        for a,b in zip(verified,pre_i):
            assert a.keys()==b.keys()and all(abs(float(a[k])-float(b[k]))<1e-8 for k in b)
        put('supplement/independent_training.json',encode(train_i))
        put('supplement/independent_programs.csv',csvfile(program_i))
        put('supplement/independent_retrieval.csv',csvfile(pre_i))
        overview+=("""
## Independent proposals

This control fixes the 36 evaluations and set selection, while the 17 skill proposals each start from the same S0 and never see any other candidate or performance. The direct control simply appends the same optional hint to S0 and uses three copies of that instruction. The offline checker verifies the 36 survivor choices from 216 training observations and all 324 test programs for these two controls. See independent_training.json, independent_programs.csv and independent_seeds.csv in supplement.

The independent_retrieval.csv file applies the main family and nearest-case rules to the independent proposals as an exploratory check after the first three seeds were inspected. It reconstructs the choice strictly from training observations and visible features. Unlike the main confirmation, these choices were not committed before collecting the test programs. It uses the original fixed rule and no additional calls.

The independent_robustness and independent_contrasts tables apply the main diagnostic checks to this control after its six seeds were available. The latter table gives independent minus each comparison, whereas independent_pairs uses the sign indicated by its own first and second columns. The standard-library verifier recomputes all reported score contrasts, including held-out code, regrouping, grouped and within-type scores and leave-one-seed-out means. The bootstrap limits are descriptive, separately computed from 10,000 paired resamples of seeds and cases within type using NumPy Generator seed 11602. The portable verifier checks their file hashes, without recreating those draws. No adjustment for multiple comparisons was made. None of these checks changes the primary comparison.
""")
        for name in ('independent_robustness','independent_contrasts'):
            put('supplement/'+name+'.csv',csvfile(rows(HERE/'tables'/(name+'.csv'))))
        extra=['gate_informed','gate_native','dev_donors','dev_donor_summary','confirm_donors','confirm_donor_summary','paired_spread','paired_programs','skillopt_stability','first_h1','first_summary','first_seeds','first_pairs','first_programs','dev_physical','confirm_physical','confirm_pairs','dev_proposal_summary',
               'confirm_proposal_summary','published_packing_summary','pfsp_reference_summary',
               'packing_transfer_summary','packing_transfer_seeds','packing_transfer_pairs','packing_sensitivity',
               'behavior_abc_seeds','behavior_abc_summary','behavior_confirm_summary','behavior_confirm_seeds',
               'regroup_abc_summary','regroup_confirm_summary','depth_programs','depth_trajectories']
        for stage in ('dev','confirm'):
            extra.extend(stage+'_rewrite_'+label for label in ('saved','seeds','summary'))
        extra+=['screen_rounds','screen_programs','switch_groups','switch_examples','switch_summary','switch_seeds','switch_pairs','switch_routes','switch_margins','packing_example']
        extra+=['flow_families','flow_family_summary','flow_resources']
        overview+='\nThe additional packing_sensitivity.csv check was added after some longer program executions failed. It recalculates Set, Fixed and Gain with a −25 failure score while retaining the original −100 results. Affected counts program slots with any execution failure out of nine, missing counts failed stream observations out of 540, and complete counts streams where all nine succeeded out of 60. Different methods can reuse a program. A failure can result from invalid code or an execution limit. The cache does not identify the cause for every failure.\n'
        overview+='\nThe scheduling probe holds the four main skill sets fixed. The 30 flow_programs.csv test columns are the Taillard 20-job problems in groups of ten with 5, 10, then 20 machines. The verifier checks the document hashes against the original routing and packing submissions and reconstructs the scores of each group from the 216 program assignments. Some are shared across methods.\n'
        overview+="""
In the main test, the largest negative difference came from seed 91706. The post hoc packing_example.csv file replays all nine Transfer programs on all 40 packing streams there. Each action is the zero-based index within the open bins that fit the arriving item, in opening order. The last option always creates a fresh bin. The field opened counts fresh choices made while at least one existing bin could fit the item. Taking that option can sometimes be reasonable. These rows describe the original outcomes, without changing the algorithms. The portable checker reconstructs costs and the Best Fit reference directly from these decisions.
"""
        extra+=['precheck_seeds','precheck_summary','precheck_pairs','precheck_design','context_inputs','format_control','format_summary']
        overview+='\nThe format control equates texts that differ only in heading level or a terminal full stop. Every way to retain one slot per distinct normalized text is counted. Recompute scores with the supplied document fingerprints. The archive contains no private text and therefore cannot independently attest to the text normalization itself.\n'
        overview+='\nIn the SkillOpt context comparison, the optimizer request seed is derived from the request tag before storage appends .json. context_inputs.csv counts shared tags, so it is clear which requests can be matched directly. A correction to the offline tag check affected no model input, training outcome or readout. The optimizer trajectories can diverge.\n'
        put('supplement/switches.md',(HERE/'switches.md').read_bytes())
        overview+='\nThe precheck tables combine the previously planned reference fallback with the option to choose a document before writing a program. This combination is exploratory. After selection by family or neighbors, use the reference on all cases for that implementation and problem if any design case failed or the 28-case mean was negative. No new calls. Test failures still score -100 if the program passed the design check. Fallback rates are weighted by the pre-write selection probabilities, with equal weight in ties. The primary results keep every failure penalty.\n'
        overview+='\nWithin a given problem, size and setting, switch_groups.csv reports the ten cases in original instance order. Slots 1–3 indicate the winner even under the strict repeat check. A zero indicates no decisive winner and x indicates an execution failure. The switch files describe an exploratory diagnostic. See supplement/switches.md for the rule and when it was chosen.\n'
        for task in ('context','independent','allocation','use','rules','flow','token','depth','paired','screen'):
            extra.extend(task+'_'+label for label in ('seeds','summary','pairs'))
            if task not in ('context','use'):extra.append(task+'_physical')
        for name in extra:
            data=rows(HERE/'tables'/(name+'.csv'))
            assert not any(k in data[0]for k in ('prompt','response','doc','source','skill','key','error','instruction','text'))
            assert all(len(str(u))<260 for r in data for u in r.values())
            put('supplement/'+name+'.csv',csvfile(data))
        overview+=('\nSupplementary CSVs contain descriptive totals, paired differences and results by seed. These files are integrity checked. '
           'The portable script recomputes core scores, the 36 regroupings, within-type decompositions, matched H1, H2 and H4 study scores, saved versus rewritten results, and the interleaved SkillOpt results. It checks that repeated H2/H4 test pairs have matching prefix digests. '
           'The rewrite files hold skill text and selection instances fixed. They compare retained code with new implementations, keeping each method’s own program count or using one per slot for both. All subsets with the specified size are averaged. No test outcomes enter these columns. The original codes were selected partly for their scores here. '
           'Physical counts describe new metered replies. Context has its physical counts in paid_calls and paid_tokens in context_seeds.csv. '
           'The rules, flow, token, allocation, independent and use tables cover task wording, scheduling transfer, the token window, the allocation comparison, the two extra controls and practical deployment. '
           'The screen tables are a separate exploratory study of four proposals followed by two rechecks per generation under the same 36 opportunities as Transfer. Only the two checked proposals can enter survivor selection. Five extra skill proposals are charged. '
           'The separate SkillOpt stability CSV records the earlier detailed-starter experiment and the A/B/C simple starter. The final Set uses three implementations per slot. Both last columns use the 36 selection cases, one implementation per slot and an average over the 27 possible fresh trios. '
           'In the donor records, outside_live indicates a candidate outside the retained set at proposal time. A recorded excerpt proves that it was available to the writer. These logs cannot establish whether the writer used it. '
           'The gate files cover all SkillOpt update decisions after initialization in confirmation and its separate optimizer context comparison. Hard counts the fraction beating the reference. The optimizer uses soft, a positive affine transform of the mean selection score. '
           'The paired files contain an extra, interleaved comparison of two coding instructions on the same six SkillOpt sets at 36 opportunities. Each condition generated 162 fresh programs. '
           'In the depth tables, 4-18-2 means four successive drafts in a training search, 18 opportunities and two successive drafts per new implementation at test time. '
           'The direct fixed-hint control does no training. Reusing a program across different tests does not turn it into an independent training run.\n')
        overview+='\nThe worked CVRP example in switch_routes.csv gives all 90 complete routes for the ten small, normal-capacity maps, with depot 0 inserted for every return. The verifier checks feasibility, distances, reference costs and links each score to the archived test implementation.\n'
    put('README.md',overview.encode())
    put('manifest.json',encode(dict(format='skill-s-portfolio-outcomes-v1',results=totals,chosen=answer,
        files={k:sha(b)for k,b in files.items()})))
    for k,b in files.items():
        assert b'/Users/'not in b and b'Bearer 'not in b and b'api_key' not in b
    independent.check(files.__getitem__)
    if check:print('Checked in memory only.');return
    assert shutil.disk_usage(HERE).free>40.25*2**30
    tmp=OUT.with_suffix('.building')
    with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=4)as z:
        for name,blob in sorted(files.items()):z.writestr(name,blob)
    with zipfile.ZipFile(tmp)as z:
        assert z.testzip()is None
        assert all(z.read(k)==v for k,v in files.items())
    tmp.replace(OUT)
    print(OUT.name,OUT.stat().st_size,'bytes')
if __name__=='__main__':
    assert sys.argv[1:]in (['abc'],['final'],['check'])
    build(['abc','dev','confirm']if sys.argv[1]=='final'else['abc'],sys.argv[1]=='check')

