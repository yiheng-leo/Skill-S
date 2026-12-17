"""Publish the offline report after each fully paired checkpoint. No model or evaluator calls."""
import argparse
import fcntl
from pathlib import Path
import time
from report import publish
from report_scores import read


def emit_ready(root,out):
    checkpoint=root/'report_input.json'
    if not checkpoint.is_file():
        return False
    payload=read(checkpoint)
    rows=payload['runs']
    if len(rows)>3: raise ValueError('Unexpected number of paired checkpoints')
    for n in range(1,len(rows)+1):
        partial=n<3
        prefix=f'interim-{n}-of-3-' if partial else ''
        final_pdf=out/(prefix+'smoke-compare-report.pdf')
        if not final_pdf.is_file():
            publish(root,out,partial,payload={**payload,'runs':rows[:n]})
    return len(rows)==3


def watch(root,out,interval,once):
    out.mkdir(parents=True,exist_ok=True)
    with (out/'.report-watcher.lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print('A report watcher is already active here.',flush=True)
            return
        while True:
            if emit_ready(root,out) or once:
                return
            time.sleep(interval)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('run_directory',type=Path)
    cli.add_argument('--output',type=Path)
    cli.add_argument('--interval',type=int,default=30)
    cli.add_argument('--once',action='store_true',help='Publish completed checkpoints and exit immediately.')
    args=cli.parse_args()
    if args.interval<1:cli.error('Interval must be positive.')
    watch(args.run_directory,args.output or args.run_directory/'reports',args.interval,args.once)
