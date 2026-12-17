"""Draw verified selection curves from completed CS/LS and native SkillOpt training runs."""
import argparse
import csv
import importlib.util
from itertools import accumulate
import os
from pathlib import Path
from statistics import fmean
import sys
import tempfile
import time

from report import equivalent, from_native_chain, read, set_score

ROOT = Path(__file__).resolve().parent
SEEDS = (201,202,203)
METHODS = ('Skill-S · CS/LS','SkillOpt')
SLOTS = tuple(range(3,37,3))


def extract(root,csls,seeds,protocol):
    selection_ids = [c['id'] for c in read(root/'instances.json')['selection']]
    assert len(set(selection_ids))==len(selection_ids)==36
    curves = {}
    for seed in seeds:
        directory = root/csls/f'seed-{seed}'
        state = read(directory/'state.json')
        if (state['config']['protocol'],state['config']['seed']) != (protocol,seed):
            raise ValueError('Wrong CS/LS implementation or seed.')
        rounds = state['rounds']
        if len(rounds)!=12 or len(state['history'])!=36 or [r['generation'] for r in rounds]!=list(range(12)):
            raise ValueError('Expected one completed selection round per three candidate opportunities.')
        by = {m['id']:m for m in state['members']}
        for candidate in by.values():
            record = read(root/'records'/(candidate['eval_tag']+'.json'))
            if not equivalent(record['selection'],candidate['selection']):
                raise ValueError('CS/LS retained candidate validation vector disagrees with its actual evaluation.')
        cs = [set_score([by[i]['selection'] for i in r['retained']]) for r in rounds]
        if not equivalent(cs,[r['selection_mean'] for r in rounds]):
            raise ValueError('Reconstructed CS/LS scores disagree with the outer-loop checkpoint.')
        cs_final = read(directory/'final.json')['docs']
        if {m['id'] for m in cs_final} != set(rounds[-1]['retained']):
            raise ValueError('Final CS/LS text set differs from last retained set.')
        native = root/'skillopt'/f'seed-{seed}'
        histories=[]
        for slot in range(3):
            chain=native/f'chain-{slot}'
            src = chain/'native'/'selection_eval_baseline'/'adapter-results.json'
            assert [r['id'] for r in read(src)] == selection_ids
            histories.append(from_native_chain(chain))
            assert len(histories[-1])==12
        so = [set_score(v) for v in zip(*histories, strict=True)]
        if not equivalent(cs[:1],so[:1]):
            raise ValueError('Methods did not begin with the same evaluated starter set.')
        for method,curve in zip(METHODS,(cs,so),strict=True):
            curves[method,seed] = list(curve),list(accumulate(curve,max))
    return curves


def render(curves,seeds,out,*,legacy=False):
    os.environ.setdefault('MPLCONFIGDIR',str(Path(tempfile.gettempdir())/'skill-s-mpl-cache'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.ticker import MaxNLocator
    from PIL import Image
    out.mkdir(parents=True,exist_ok=True)
    with (out/'selection-curves.csv').open('w',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['method','seed','candidate_opportunities','current_set_score','best_at_round_end'])
        for method in METHODS:
            for seed in seeds:
                current,best=curves[method,seed]
                w.writerows((method,seed,k,a,b) for k,a,b in zip(SLOTS,current,best,strict=True))
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'pdf.fonttype':42})
    colors={METHODS[0]:'#006A83',METHODS[1]:'#AC4E00'}
    styles={METHODS[0]:'-',METHODS[1]:'--'}
    fig,axes=plt.subplots(2,4,figsize=(12.8,6.2),sharex=True,sharey=True,
                          gridspec_kw={'width_ratios':[1.22,1,1,1]})
    for j,seed in enumerate((None,*seeds)):
        for i in (0,1):
            ax=axes[i,j]
            for m in METHODS:
                ys=([fmean(col) for col in zip(*(curves[m,s][i] for s in seeds),strict=True)]
                    if seed is None else curves[m,seed][i])
                ax.step(SLOTS,ys,where='post',lw=2.1 if seed is None else 1.5,
                        color=colors[m],ls=styles[m])
                ax.plot(SLOTS[-1],ys[-1],marker='o' if m==METHODS[0] else 's',
                        color=colors[m],markersize=3,clip_on=False)
            ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
            ax.set(xlim=(2.5,36.6),xticks=(3,12,24,36),axisbelow=True)
            ax.grid(axis='y',color='#D2D8DB',linewidth=.65)
            ax.spines[['top','right']].set_visible(False)
            if i==0:
                ax.set_title('Three-seed mean' if seed is None else f'Seed {seed}',fontsize=12,pad=8)
            if j==0:
                ax.set_facecolor('#F4F7F8')
                ax.set_ylabel(('Current set score','Best score so far')[i],fontsize=11)
    handles=[Line2D([0],[0],color=colors[m],linestyle=styles[m],lw=2.2,label=m) for m in METHODS]
    fig.legend(handles=handles,loc='upper center',bbox_to_anchor=(.52,.998),ncol=2,frameon=False)
    fig.subplots_adjust(left=.074,right=.985,bottom=.15,top=.84,wspace=.22,hspace=.23)
    fig.text(.52,.06,'Cumulative candidate opportunities across three slots',ha='center',fontsize=11)
    if legacy: fig.text(.99,.009,'Renderer validation on earlier trials',ha='right',fontsize=8,color='#666')
    for ext in ('png','pdf'):
        fig.savefig(out/f'selection-curves.{ext}',dpi=180,facecolor='white')
    plt.close(fig)
    with Image.open(out/'selection-curves.png') as img:
        img.verify()
    pdf=(out/'selection-curves.pdf').read_bytes()
    assert pdf.startswith(b'%PDF-') and b'%%EOF' in pdf[-1024:]
    print(f'Verified figure and underlying CSV at {out}',flush=True)
    for seed in seeds:
        print(seed,[(m,round(curves[m,seed][0][-1],3),round(curves[m,seed][1][-1],3)) for m in METHODS],flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wait',action='store_true',help='wait for all 12 completed training artifacts')
    parser.add_argument('--validate-old',action='store_true',help='validate against earlier seeds, save only to a temporary directory')
    a=parser.parse_args()
    if importlib.util.find_spec('matplotlib') is None:
        interpreter=Path('/Library/Frameworks/Python.framework/Versions/3.10/bin/python3')
        if interpreter.exists() and Path(sys.executable).resolve()!=interpreter.resolve():
            os.execv(str(interpreter),[str(interpreter),str(Path(__file__).resolve()),*sys.argv[1:]])
        raise RuntimeError('Matplotlib required for scientific plots')
    if a.validate_old:
        with tempfile.TemporaryDirectory() as temp:
            seeds=(101,102,103)
            render(extract(ROOT,'skills',seeds,'design-both-anchor-v1'),seeds,Path(temp),legacy=True)
        return
    def expected_files():
        for s in SEEDS:
            yield ROOT/'format-study'/f'seed-{s}'/'final.json'
            for j in range(3):
                yield ROOT/'skillopt'/f'seed-{s}'/f'chain-{j}'/'final.json'
    files=list(expected_files())
    while not all(p.is_file() for p in files):
        if not a.wait:
            sys.exit(f'{sum(p.is_file() for p in files)}/{len(files)} final artifacts. Use --wait to render on completion.')
        time.sleep(12)
    values=extract(ROOT,'format-study',SEEDS,'open-format-csls-v1')
    out=ROOT/'format-study'/'figures'
    render(values,SEEDS,out)
    (out/'caption.md').write_text(
        'Top: retained set after each complete group of three candidate opportunities. Bottom: highest complete-group selection score observed up to that point in each training seed. '
        'An opportunity counts even if the proposed text is unchanged or rejected. The first group contains the three shared starter skills. '
        'Each point uses the highest score among the three retained skills on each of the 36 selection instances, averaged across instances. Higher is better. '
        'The left column averages the three corresponding seed trajectories. Best-so-far means the mean of the three within-seed running maxima. '
        'An individual native gate can improve its own document even if the joint set score falls. Flat regions describe progress at this budget.\n'
    )

if __name__=='__main__':
    main()
