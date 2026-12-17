"""Run the registered second discovery seed only when the first improves."""
from concurrent.futures import ThreadPoolExecutor
import json
from time import sleep
from train import ROOT,train

def final(seed):
    scores=[]
    for variant in ("","-tracefeedback"):
        path=ROOT/"skills"/f"{seed}-sequential{variant}.json"
        if not path.exists(): return None
        state=json.loads(path.read_text())
        if len(state["history"])<9:return None
        scores.append(max(r["selection_mean"] for r in state["history"] if r["slot"]==2))
    return scores

if __name__=="__main__":
    while (scores:=final(17)) is None:sleep(5)
    if scores[1]>scores[0]:
        with ThreadPoolExecutor(2) as ex:
            tasks=[ex.submit(train,18,"sequential",2,v) for v in ("standard","tracefeedback")]
            for t in tasks:t.result()
    print("seed17 (standard, richer)",scores,"seed18",final(18),flush=True)
