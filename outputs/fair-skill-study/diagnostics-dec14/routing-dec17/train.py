"""Run one committed training cell. Does not choose the trial budget from scores."""
from inner20 import *
import native20 as native
import set20 as group
def seal_methods():
    init()
    native.check_config()
    specs={n:sha(ROOT/n)for n in ('native20.py','set20.py','train.py')}
    specs['upstream']=c.opt.pinned.REVISION
    specs['tasks']=digest(TASK)
    specs['manifest']=digest(read(ROOT/'design.json'))
    return seal(ROOT/'training.json',specs)
def offline():
    native.check_config()
    assert verif()==read(ROOT/'design.json')
    # Synthetic arrays test bookkeeping only, never used by the optimizers.
    import numpy as np
    x=np.full((3,3,80),2.)
    assert group.rank(x)==(0,2.,2.)
    y=x.copy();y[0,:,0]=-100
    assert group.rank(y)[0]==-1
    z=x.copy();z[1,:,56:]=10;z[2,:,:56]=6
    assert group.rank(z)[1]==8
    assert set(group.schedule(i) for i in range(3,63))==set(OPS)
    print('Verified paired cost schedule, split weighting and failure-first rule',flush=True)
def execute(seed,a,who,rounds):
    check()
    assert seed in SEEDS and a in STARTS and who in ('set','0','1','2')
    assert 21<=rounds and (seed!=SEEDS[0] or rounds==21)
    stamp=seal_methods()
    if seed!=SEEDS[0]:assert (ROOT/'seed1-budget.json').exists()
    if rounds>21:
        permit=read(home(seed,a)/'extension'/f'r{rounds:03d}.json')
        assert permit['extend']==('set'if who=='set'else 'opt') and permit['rounds']==rounds
    guard()
    s=Study(seed,a).enable()
    print('BEGIN',time.ctime(),seed,a,who,rounds,flush=True)
    if who=='set':docs=group.run(s,rounds-1)
    else:docs=[native.run(s,int(who),rounds)]
    assert all(d.strip() and len(d)<=LIMIT for d in docs)
    print('END',time.ctime(),seed,a,who,rounds,flush=True)
if __name__=='__main__':
    os.nice(10)
    if sys.argv[1:]==['check']:offline()
    else:execute(int(sys.argv[1]),sys.argv[2],sys.argv[3],int(sys.argv[4]))

