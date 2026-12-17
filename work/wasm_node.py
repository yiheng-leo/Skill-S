"""CPython-WASI callable harness, one bounded child at a time with no host mounts or environment."""
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from skill_s import evaluation
from wasm_cpython import SHA256, WORKER

HERE=Path(__file__).resolve().parent
class NodeWasiEvaluator:
    def __init__(self):
        self.node=shutil.which("node")
        if self.node is None:
            raise RuntimeError("Node.js not available")
        binary=HERE / "wasmtools/python312.wasm"
        if hashlib.sha256(binary.read_bytes()).hexdigest()!=SHA256:
            raise RuntimeError("Unverified WASI module")
        self.harness=Path(evaluation.__file__).read_text()+WORKER

    def __call__(self,source,instances):
        cases=[json.dumps([source, inst, evaluation.ENTRY[inst["family"]]]) for inst in instances]
        args=[self.node,'--no-warnings','--v8-pool-size=1','--liftoff-only',
              '--wasm-num-compilation-tasks=1','--wasm-max-mem-pages=2048',
              '--max-old-space-size=64',str(HERE/'wasmtools/runner.mjs')]
        try:
            p=subprocess.run(args,input=json.dumps({"harness":self.harness,"cases":cases}),
                       capture_output=True,text=True,env={"PATH":"/usr/bin:/bin"},timeout=7+len(cases))
            if p.returncode:
                raise RuntimeError(f"Node-WASI process failed: {p.stderr[:150]}")
            rows=json.loads(p.stdout)
        except subprocess.TimeoutExpired:
            if len(instances)>1:
                m=len(instances)//2
                return self(source,instances[:m])+self(source,instances[m:])
            return [{"error":"Time budget exceeded"}]
        results=[]
        for i, row in zip(instances,rows,strict=True):
            if "error" in row: results.append({"error":str(row["error"])[:300]})
            else:
                try: results.append({"cost":evaluation.replay_cost(i,row["actions"])})
                except (ValueError,TypeError,KeyError,OverflowError):results.append({"error":"Invalid trace"})
        return results
