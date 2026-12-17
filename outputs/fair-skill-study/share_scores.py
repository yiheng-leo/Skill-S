"""Reuse completed deterministic scores across already frozen arms on an identical panel."""
import hashlib
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARMS = [ROOT/'confirmation', ROOT/'action'/'confirmation', ROOT/'stability'/'confirmation']


def main():
    while not all((p/'results.json').exists() for p in ARMS):
        ready = [p for p in ARMS if (p/'instances.json').exists() and (p/'frozen.json').exists()]
        if len(ready)>1:
            signatures = {hashlib.sha256((p/'instances.json').read_bytes()).digest() for p in ready}
            if len(signatures) != 1:
                raise ValueError('Cannot share scores across different instance panels')
            for p in ready:
                (p/'program-scores').mkdir(exist_ok=True)
            for src in ready:
                for f in (src/'program-scores').glob('*.json'):
                    if len(f.stem) != 64:
                        continue
                    for dst in ready:
                        target = dst/'program-scores'/f.name
                        if not target.exists():
                            try:
                                os.link(f,target)
                            except FileExistsError:
                                pass
        time.sleep(5)


if __name__ == '__main__':
    main()
