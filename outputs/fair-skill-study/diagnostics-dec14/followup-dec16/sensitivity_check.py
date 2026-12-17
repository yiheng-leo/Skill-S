"""Resolve the local regroup.py before the legacy experiment adds its paths."""
from pathlib import Path
import regroup
assert Path(regroup.__file__).resolve()==Path(__file__).resolve().with_name('regroup.py')
import runpy
runpy.run_path(str(Path(__file__).with_name('sensitivity.py')),run_name='__main__')
