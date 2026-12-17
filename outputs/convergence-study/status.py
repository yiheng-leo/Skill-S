from pathlib import Path
import json,collections
root=Path(__file__).resolve().parent
def ls():
    print('responses',sum(1 for _ in (root/'usage.jsonl').open()))
    print('skills',[(p.stem,len(json.loads(p.read_text())['candidates'])) for p in sorted((root/'skills').glob('*.json')) if 'candidates' in json.loads(p.read_text())])
    print('fixed',[(p.stem,len(json.loads(p.read_text()))) for p in (root/'control').glob('*.json')])
    print('opt steps',[(str(p.parent.parent.relative_to(root)),len(json.loads(p.read_text()))) for p in sorted((root/'opt').glob('seed-*/chain-*/native/history.json'))])
if __name__=='__main__':ls()
