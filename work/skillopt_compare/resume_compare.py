"""Resume the existing checkpoint when CityU's HTTPS endpoint is available."""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import json
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[2] / 'runs/skillopt-compare'
ROUTE = 'https://llm.cs.cityu.edu.hk/v1/models'
PY_PDF = sys.executable

def check():
    try:
        with urlopen(Request(ROUTE, method='GET'),timeout=12) as r:
            return r.status == 200
    except HTTPError as err:
        return err.code in (401,403,404,405)
    except OSError:
        return False

def record(event):
    with (ROOT/'recovery.jsonl').open('a') as f:
        f.write(json.dumps(dict(at=datetime.now(timezone.utc).isoformat(timespec='seconds'),event=event))+'\n')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--mode',choices=['mixed','specialists'],required=True)
    mode=parser.parse_args().mode
    if json.loads((ROOT/'protocol.json').read_text())['mode']!=mode: raise ValueError('Mode mismatch')
    log=ROOT/'coordinator.log'
    while not (ROOT/'repeat-3/complete.json').is_file():
        if not check():
            record('CityU HTTPS unavailable; no model request')
            time.sleep(60)
            continue
        record('CityU HTTPS reachable; resuming')
        start=log.stat().st_size
        with log.open('ab') as f:
            child=subprocess.run([sys.executable,'-u',str(HERE/'compare_skillopt.py'),'--mode',mode],stdout=f,stderr=subprocess.STDOUT)
        if child.returncode==0:
            break
        with log.open('rb') as f:
            f.seek(start)
            text=f.read().decode(errors='replace')
        if 'CityU service retries exhausted' not in text:
            record('Coordinator returned non-transient failure; inspect coordinator.log')
            sys.exit(child.returncode)
        record('CityU retries exhausted; waiting for a healthy connection')
        time.sleep(60)
    old=ROOT.parent/'smoke-compare'
    subprocess.run([PY_PDF,str(HERE/'report_three.py'),str(old),str(ROOT)],check=True)
    record('all three results and final report complete')

if __name__=='__main__': main()
