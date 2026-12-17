"""Read complete blocks only, compare the same seeds and verify all summary arithmetic."""
import json,math,statistics as stats
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
read=lambda p:json.loads(p.read_text())
names=dict(initial='共同起点',native='SkillOpt',skills='Skill-S 结构化',individual='仅末轮按个人选',free='Skill-S 全文重写')
methods=list(names)
def compute():
    data={m:{} for m in methods}
    blocks=[]
    for i in (301,401):
        base=ROOT/'neutral-study'/f'cohort-{i}';free=ROOT/'free-study'/f'cohort-{i}'
        if not all((p/'results.json').exists() for p in (base,free)):continue
        assert read(base/'instances.json')==read(free/'panel.json')
        blocks.append(i)
        for p in (base,free):
            r=read(p/'results.json')['by_seed']
            for m,rs in r.items():
                for seed,v in rs.items():
                    assert seed not in data[m] and int(seed) in range(i,i+3)
                    obs={k:v[k] for k in ('set','gain','within_family_gain','worst_fifth','invalid_case_draws','best_single')}
                    obs.update(v['by_family'])
                    assert abs(obs['set']-stats.mean(v['by_family'].values()))<1e-8
                    assert abs(obs['set']-obs['gain']-obs['best_single'])<1e-8
                    data[m][seed]=obs
    seeds=[str(i+j) for i in blocks for j in range(3)]
    eq=read(HERE/'equal-draws.json');third=read(HERE/'third-slot.json');pre=read(HERE/'train-choice.json')
    for m in methods:
        assert list(sorted(data[m]))==seeds
        for s in seeds:
            r=data[m][s]
            t=eq[m][s]['score'];u=third[m][s]['averages']
            v=pre[m][s]['policies']
            assert abs(t['U']-r['set'])<1e-8 and abs(t['U']-t['UF']-r['within_family_gain'])<1e-8
            assert abs(v['oracle']['score']-r['set'])<1e-8
            r.update(early=v['family']['score'],group=v['group']['score'],size=v['size']['score'],redraw=t['new_code_gain'],fixed=t['LF'],slot=t['L'],
                aaa=u['AAA'],aba=u['AAB'],abb=u['ABB'],abc=u['ABC'],abc_strict=float(min(u['abc_aba'],u['abc_abb'])>1e-9))
    metrics=list(data['skills'][seeds[0]])
    def mean(m,k,s=seeds):return stats.fmean(data[m][i][k] for i in s)
    means={m:{k:mean(m,k) for k in metrics} for m in methods}
    def ci(a,b,metric):
        vec=[data[a][s][metric]-data[b][s][metric] for s in seeds]
        x=stats.fmean(vec);d=stats.stdev(vec)/math.sqrt(len(vec))*(2.570581835636314 if len(vec)==6 else 4.30265272975)
        return dict(diff=x,values=vec,lo=x-d,hi=x+d,wins=sum(t>1e-9 for t in vec))
    diffs={a+'-'+b:{k:ci(a,b,k) for k in metrics} for a,b in [('skills','native'),('skills','initial'),('skills','individual'),('free','native'),('free','initial'),('native','initial')]}
    if len(blocks)==2 and (ROOT/'neutral-study/statistics.json').exists():
        formal=read(ROOT/'neutral-study/statistics.json')
        for k in ('set','gain','within_family_gain'):
            x=formal['paired']['skills vs native'][k]
            assert abs(diffs['skills-native'][k]['lo']-x['t95_df5'][0])<1e-7
    return dict(blocks=blocks,seeds=seeds,data=data,means=means,comparisons=diffs)
if __name__=='__main__':
    obj=compute()
    (HERE/'evidence.json').write_text(json.dumps(obj,indent=1,allow_nan=False))
    for k,v in obj['comparisons'].items():print(k,round(v['set']['diff'],3),[round(v['set'][q],3)for q in ('lo','hi')])

