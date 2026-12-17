"""Local archive only. Uses retained sources as strings. Does not execute generated code."""
from analyze_rounds import read,DIR,sha,digest, families
import json
def main():
    p=read('frozen.json')
    sel=read('scores.json')['rows']
    v={}
    for t in p['jobs']:
        a=read(f'../records/{t}.json')
        assert {k:digest(c) for k,c in a['sources'].items()}==sel[t]['code']
        v[t]=dict(sources=a['sources'],draft_selected=a['selected'])
    assert len(v)==len(p['jobs'])
    (DIR/'test-programs.json').write_text(json.dumps(v,ensure_ascii=False,indent=1))
    f=read('../instances.json')
    assert sha('../instances.json')==read('training-lock.json')['source']['instances.json']
    (DIR/'training-inputs.json').write_bytes((DIR.parent/'instances.json').read_bytes())
    print(len(v)*3,'test programs matched hashes')
if __name__=='__main__':main()
