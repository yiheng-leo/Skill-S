"""Create missing destinations for the original atomic saver before local jobs."""
from pathlib import Path
import os,shutil
here=Path(__file__).resolve().parent
def setup():
    os.umask(0o077)
    assert shutil.disk_usage(here).free>40.25*2**30
    for s in [91501,91502,91503,91601,91602,91603]:
        for cond in ('original','clarified'):
            (here/'rewrite-check'/cond/str(s)/'cases').mkdir(exist_ok=True,parents=True)
    for s in range(91701,91707):
        for group in ('context','independent','depth','screen'):
            for name in ('scored','.call-locks','cache-locks'):
                (here/group/str(s)/name).mkdir(exist_ok=True,parents=True)
        for k,role,n in [(4,'train',36),(4,'follow_readout',9),(2,'follow_readout',9)]:
            base=here/'depth'/str(s)/f'h{k}'/'impl'/role/str(s)
            for i in range(n):
                (base/f'{i:03d}').mkdir(exist_ok=True,parents=True)
if __name__=='__main__':setup()
