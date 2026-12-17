"""Verify stored experiment data and export its held-out winner map, PDF, and final skills.

This command works entirely from saved records. It never executes a generated heuristic.
Use the bundled Python with reportlab and pypdf.
"""
import argparse
import ast
import csv
import json
import math
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from pypdf import PdfReader
from report import FAMILIES, TOL, build, fmt
from three_controls import score as score_three


def read(path):
    return json.loads(path.read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(value, saved, label):
    if isinstance(value, (list, tuple)):
        require(isinstance(saved, (list, tuple)) and len(saved)==len(value), f'{label}: shape mismatch')
        for i,(x,y) in enumerate(zip(value,saved)):
            check(x,y,f'{label}[{i}]')
    elif isinstance(value, dict):
        require(isinstance(saved,dict) and saved.keys()==value.keys(), f'{label}: keys mismatch')
        for k in value:
            check(value[k],saved[k],f'{label}/{k}')
    elif isinstance(value,float):
        require(type(saved) in (float,int) and math.isfinite(saved)
                and math.isclose(value,saved,rel_tol=1e-12,abs_tol=1e-10), f'{label}: numeric mismatch')
    else:
        require(value==saved, f'{label}: checkpoint mismatch')


def vector(v,n,label):
    require(isinstance(v,list) and len(v)==n, f'{label}: expected {n} case scores')
    require(all(x is None or type(x) in (int,float) and math.isfinite(x) for x in v),
            f'{label}: invalid recorded score')
    return v


def complete_avg(row):
    return fmean(row) if all(x is not None for x in row) else None


def replica_avg(rows):
    return [complete_avg(c) for c in zip(*rows,strict=True)]


def per_case_best(profiles,ids):
    return {f:[min((x for x in c if x is not None),default=None)
               for c in zip(*(profiles[k][f] for k in ids),strict=True)] for f in FAMILIES}


def independent_set_report(profiles,ids):
    result={}
    for f in FAMILIES:
        cases=[]
        for col in zip(*(profiles[k][f] for k in ids),strict=True):
            best=min(((x,k) for x,k in zip(col,ids) if x is not None),default=(None,None))
            cases.append({'gap':best[0], 'winner':best[1]})
        result[f]={'instances':cases,'mean_gap':complete_avg([a['gap'] for a in cases])}
    result['mean_gap']=complete_avg([result[f]['mean_gap'] for f in FAMILIES])
    return result


def score_for_selection(profile):
    missing=fmean(sum(x is None for x in profile[f])/len(profile[f]) for f in FAMILIES)
    # The live runner uses Python 3.10 ordered sum. Python 3.12 changed float
    # summation, which can change greedy tie breaks at a machine epsilon.
    family_means=[]
    for f in FAMILIES:
        subtotal=0.0
        for x in profile[f]:
            if x is not None:
                subtotal+=x
        family_means.append(subtotal/len(profile[f]))
    gap=fmean(family_means)
    return missing,gap


def independent_survival(profiles,pool,capacity):
    individual={k:score_for_selection(profiles[k]) for k in pool}
    chosen=[min(pool,key=individual.get)]
    remaining=[k for k in pool if k!=chosen[0]]
    while len(chosen)<capacity:
        def criterion(k):
            covered=per_case_best(profiles,[*chosen,k])
            return score_for_selection(covered),individual[k]
        best=min(remaining,key=criterion)
        chosen.append(best)
        remaining.remove(best)
    return chosen


def audit(rundir):
    summary=read(rundir/'summary.json')
    cfg=read(rundir/'config.json')
    manifest=read(rundir/'manifest.json')
    hist=read(rundir/'history.json')
    check(cfg,manifest['config'],'config')
    require((cfg['population'],cfg['generations'],cfg['repeats'],cfg['inner_budget'])==(10,3,3,3),
            'This verifier expects the registered 10-skill / three-generation protocol.')
    for split in ('design','selection','test'):
        for f,n in zip(FAMILIES,cfg[split+'_counts'],strict=True):
            require(n>0 and len(manifest['instances'][split][f])==len(manifest['reference_objectives'][split][f])==n,
                    f'{split}/{f}: manifest size mismatch')
    population,ng,repeats,budget=(cfg[k] for k in ('population','generations','repeats','inner_budget'))
    require(len(hist)==ng+1,'Incomplete outer history')
    expected_dirs={f'g{g:03d}-s{i:03d}' for g in range(ng+1) for i in range(population)}
    actual_dirs={p.parent.name for p in (rundir/'skills').glob('*/member.json')}
    check(expected_dirs,actual_dirs,'completed members')
    selection={}; members={}; survivors=[]
    attempts=0
    for g in range(ng+1):
        fresh=[]
        for i in range(population):
            uid=f'g{g:03d}-s{i:03d}'
            folder=rundir/'skills'/uid
            m=read(folder/'member.json')['member']
            require(m['id']==uid and isinstance(m['skill'],str),f'{uid}: mismatched skill ID/text')
            profiles={}
            for j,f in enumerate(FAMILIES):
                ns=cfg['selection_counts'][j];nd=cfg['design_counts'][j]
                rows=[]; kept=[]
                for rep in range(repeats):
                    path=folder/f/f'replica-{rep}'
                    rec=read(path/'result.json')
                    require(len(rec['design_trials'])==budget,f'{path}: inner turn budget')
                    valid=[]
                    for turn,trial in enumerate(rec['design_trials'],1):
                        label=f'{uid}/{f}/{rep}/turn {turn}'
                        score=read(path/f'turn-{turn:02d}-score.json')
                        answer=read(path/f'turn-{turn:02d}-response.json')
                        check(trial['source'],answer['response'],label+' returned source')
                        raw=vector(score['gaps'],nd,label)
                        check(raw,trial['gaps'],label+' design vector')
                        loss=complete_avg(raw)
                        check(loss,trial['loss'],label+' design mean')
                        if loss is not None:valid.append((loss,turn,trial['source']))
                        attempts+=1
                    winner=min(valid,key=lambda t:(t[0],t[1]))[2] if valid else None
                    check(winner,rec['source'],f'{path}: kept trial')
                    row=vector(rec['selection_gaps'],ns,str(path))
                    if winner is None:
                        require(all(x is None for x in row),f'{path}: missing program scored')
                    rows.append(row);kept.append(winner)
                check(kept,m['heuristics'][f],f'{uid}/{f}: frozen sources')
                profiles[f]=replica_avg(rows)
                check(profiles[f],m['gaps'][f],f'{uid}/{f}: mean selection vector')
            members[uid]=m;selection[uid]=profiles;fresh.append(uid)
        survivors=independent_survival(selection,[*survivors,*fresh],population)
        checkpoint=hist[g]
        check(g,checkpoint['generation'],'generation index')
        check(survivors,checkpoint['survivors'],f'g{g}: survivor calculation')
        coverage=independent_set_report(selection,survivors)
        check(coverage,checkpoint['selection_best_of_set'],f'g{g}: selection coverage')
        check(coverage['mean_gap'],checkpoint['mean_gap'],f'g{g}: selection mean')
    check(hist,summary['selection_history'],'history vs final summary')
    initial=hist[0]['survivors']
    check(initial,summary['initial_ids'],'initial set')
    check(survivors,summary['final_ids'],'final set')
    check(survivors[0],summary['best_single_id'],'selection-best individual')
    test={}
    for k in dict.fromkeys([*survivors,*initial]):
        record=read(rundir/'frozen-test'/f'{k}.json')
        check(k,record['id'],f'{k} frozen')
        profile={}
        for i,f in enumerate(FAMILIES):
            rows=record['replicate_gaps'][f]
            require(len(rows)==repeats,f'{k}/{f}: frozen replicate count')
            for j,(row,src) in enumerate(zip(rows,members[k]['heuristics'][f],strict=True)):
                vector(row,cfg['test_counts'][i],f'{k}/{f}/{j} held-out')
                if src is None:require(all(x is None for x in row),f'{k}/{f}: absent program scored')
            profile[f]=replica_avg(rows)
        check(profile,record['test_gaps'],f'{k}: frozen mean')
        test[k]=profile
    for label,ids in [('initial',initial),('final',survivors)]:
        outcome=independent_set_report(test,ids)
        check(outcome,summary[f'{label}_best_of_set'],f'{label} held-out coverage')
        check({k:test[k] for k in ids},summary['test_gaps' if label=='final' else 'initial_test_gaps'],
              f'{label} held-out vectors')
        if label=='initial':check(outcome['mean_gap'],summary['initial_test_mean_gap'],'initial held-out mean')
    return cfg,manifest,summary,members,test,attempts


def winner_map(path,manifest,ids,scores):
    rows=[]
    alpha={k:chr(65+i) for i,k in enumerate(ids)}
    for f in FAMILIES:
        for j,inst in enumerate(manifest['instances']['test'][f]):
            points=[scores[k][f][j] for k in ids]
            best=min((x for x in points if x is not None),default=None)
            wins=[k for k,x in zip(ids,points) if x is not None and math.isclose(x,best,rel_tol=1e-12,abs_tol=TOL)]
            size=len(inst['items']) if f=='bp' else len(inst['coordinates'])-(f=='cvrp')
            rows.append([f,j+1,size,inst['seed'],inst.get('distribution',''),best,len(wins),
                         '|'.join(wins),'|'.join(alpha[k] for k in wins),*points])
    with path.open('w',newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(['family','case','size','seed','distribution','best_gap_pct','number_tied_for_best',
                         'winner_ids','winner_letters',*[k+'_gap_pct' for k in ids]])
        writer.writerows(rows)
    return len(rows)


def archive(path,csvfile,ids,members,rundir):
    valid=missing=0
    with ZipFile(path,'w',ZIP_DEFLATED) as z:
        for i,k in enumerate(ids):
            member=members[k]
            dest=f'{chr(65+i)}_{k}'
            z.writestr(f'{dest}/SKILL.md',member['skill'])
            for f in FAMILIES:
                for j,src in enumerate(member['heuristics'][f]):
                    key=f'{dest}/{f}/replica-{j+1}'
                    if isinstance(src,str) and src.strip():
                        try:ast.parse(src)
                        except (SyntaxError,ValueError):
                            z.writestr(key+'-unparseable-source.txt',src)
                            missing+=1
                        else:
                            z.writestr(key+'.py',src);valid+=1
                    else:
                        z.writestr(key+'-no-valid-source.txt','No usable program was retained for this replicate.\n')
                        missing+=1
        z.write(csvfile,csvfile.name)
        for n in ('config.json','summary.json','history.json','three-controls.json','three-controls-test.json'):
            z.write(rundir/n,n)
    with ZipFile(path) as z:
        require(z.testzip() is None, 'ZIP integrity check failed')
        require(len([x for x in z.namelist() if x.endswith('/SKILL.md')])==len(ids),'ZIP missing skills')
    return valid,missing


def check_pdf(pdfpath,summary,three):
    reader=PdfReader(pdfpath)
    require(len(reader.pages)==7,'Expected summary, methods and three-skill comparison')
    texts=[' '.join(page.extract_text().split()) for page in reader.pages]
    labels=('Did the skill set help?', 'How each skill was scored', 'What changed during search?',
            'Who won each test?', 'How large was EoH-S?', 'The final skill set', 'Would three skills be enough?')
    for i,title in enumerate(labels):
        require(title in texts[i] and len(texts[i])>200,f'Incomplete PDF page {i+1}')
    require('技能' in texts[0] and '先平均' in texts[1] and '并列' in texts[3],
            'Chinese gloss text extraction failed')
    for f in FAMILIES:
        require(fmt(summary['final_best_of_set'][f]['mean_gap']) in texts[0],f'PDF summary for {f}')
    require(fmt(summary['final_best_of_set']['mean_gap']) in texts[0],'PDF overall score')
    require(all(uid in texts[3] and uid in texts[5] for uid in summary['final_ids']),
            'Winner map or appendix missing a finalist')
    for mode in three['test_metrics'].values():
        for stats in mode.values():
            require(fmt(stats['mean_gap']) in texts[6],'Missing three-control PDF gap')
    require('十份' in texts[6],'Missing Chinese comparison')
    links=[]
    for ref in reader.pages[4].get('/Annots',[]):
        obj=ref.get_object()
        if '/A' in obj:links.append(obj['/A'].get('/URI',''))
    require(len(links)==3 and {url.split('/')[2] for url in links}==
            {'ojs.aaai.org','arxiv.org','github.com'},'PDF primary source links')
    outlines=[]
    def flatten(seq):
        for x in seq:
            if isinstance(x,list):flatten(x)
            else:outlines.append((str(x.title),reader.get_destination_page_number(x)))
    flatten(reader.outline)
    require(all((title,i) in outlines for i,title in enumerate(labels)),'Missing results page bookmarks')
    for i,k in enumerate(summary['final_ids']):
        require((chr(65+i)+'  '+k,5) in outlines,f'Missing principle bookmark for {k}')


def finish(rundir):
    three=score_three(rundir)
    cfg,manifest,summary,members,test,turns=audit(rundir)
    ids=summary['final_ids']
    with TemporaryDirectory(dir=rundir,prefix='.export-') as tmp:
        stage=Path(tmp)
        winners=stage/'held-out-winner-map.csv'
        n=winner_map(winners,manifest,ids,test)
        pdfpath=stage/'skill-s-real-experiment.pdf'
        build(rundir,pdfpath)
        check_pdf(pdfpath,summary,three)
        zipfile=stage/'skill-s-real-final-artifacts.zip'
        valid,missing=archive(zipfile,winners,ids,members,rundir)
        require(valid+missing==len(ids)*len(FAMILIES)*cfg['repeats'],'Final source slots')
        for output in (winners,zipfile,pdfpath):
            output.replace(rundir/output.name)
    print(f'Verified {len(members)} candidates, {turns} design turns, '
          f'{len(summary["selection_history"])} greedy selections and {n} held-out cases.')
    print(f'Final set: {valid} Python sources and {missing} missing or unparseable source records.')
    print(rundir/'skill-s-real-experiment.pdf')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_dir',type=Path)
    finish(parser.parse_args().run_dir.resolve())
