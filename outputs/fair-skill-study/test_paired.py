import paired_train as pt
from pathlib import Path
from types import SimpleNamespace
import tempfile,json
def run():
    count=[]
    def evaluate(tag,skill):
        count.append(tag)
        v=int(skill[-2:])
        return dict(mode='sequential',skill=skill,design=[v]*84,selection=[v]*36,sources=dict.fromkeys(pt.FAMILIES,'x'))
    fake=SimpleNamespace(evaluate=evaluate,STARTERS=['a01','a02','a03'])
    def author(env,tag,g,j,old):
        assert len(old)==3
        return 'CS',[m['id'] for m in old],tag.split('/')[-1]
    with tempfile.TemporaryDirectory() as t:
        d=Path(t)
        pt.train(fake,101,d,author=author)
        pt.train(fake,101,d,author=author)
        state=json.loads((d/'state.json').read_text())
        assert len(set(count))==36 and len(count)==36
        assert state['history'][-1]['retained']==['s16','s17','s18']
        assert state['history'][6]['retained']==['s01','s02','s03']
        assert len(state['history'])==36 and len(state['rounds'])==6
        assert pt.low([10,30],[30,10])==[17.5,17.5]
        print('OK')
if __name__=='__main__':run()
