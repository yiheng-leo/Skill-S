"""Bounded CPython 3.12 worker. All code execution happens inside a fresh WASI store."""
import hashlib
import json
from pathlib import Path

from skill_s import evaluation

HERE = Path(__file__).resolve().parent
SHA256 = "e5dc5a398b07b54ea8fdb503bf68fb583d533f10ec3f930963e02b9505f7a763"

WORKER = '''
import sys, json
source, instance, entry = json.loads(sys.argv[1])
actions = []
try:
    ns = {"__name__": "candidate"}
    exec(compile(source, "<heuristic>", "exec"), ns)
    objective(instance, ns[entry], record=actions)
    print(json.dumps({"actions":actions}))
except Exception as exc:
    print(json.dumps({"error":type(exc).__name__ + ": " + str(exc)[:300]}))
'''

class WasiEvaluator:
    def __init__(self):
        import wasmtime
        self.lib = wasmtime
        content = (HERE/"wasmtools/python312.wasm").read_bytes()
        if hashlib.sha256(content).hexdigest() != SHA256:
            raise RuntimeError("Unexpected CPython WASM digest")
        cfg = wasmtime.Config()
        cfg.parallel_compilation = False
        cfg.consume_fuel = True
        # Wasmtime default pooling reservations can exceed limits on constrained machines.
        self.engine = wasmtime.Engine(cfg)
        self.runtime = wasmtime.Module(self.engine, content)
        self.linker = wasmtime.Linker(self.engine)
        self.linker.define_wasi()
        self.source = Path(evaluation.__file__).read_text() + WORKER

    def __call__(self, source, instances):
        return [self.one(source, inst) for inst in instances]

    def one(self, source, instance):
        output = bytearray()
        def capture(chunk):
            if len(output)<65536:
                output.extend(chunk[:65536-len(output)])
            return len(chunk)
        with self.lib.Store(self.engine) as store:
            store.set_limits(memory_size=128 << 20)
            store.set_fuel(1_250_000_000)
            wasi = self.lib.WasiConfig()
            payload = json.dumps([source, instance, evaluation.ENTRY[instance["family"]]])
            wasi.argv = ["python", "-I", "-S", "-c", self.source, payload]
            wasi.stdout_custom = capture
            # No host state is inherited. WASI filesystem, env, network and stdin
            # remain unavailable. Fuel bounds raw WASM instructions as well as Python.
            store.set_wasi(wasi)
            try:
                app = self.linker.instantiate(store, self.runtime)
                app.exports(store)["_start"](store)
            except self.lib.ExitTrap as exc:
                if exc.code: return {"error": f"sandbox exit {exc.code}"}
            except self.lib.Trap as exc:
                return {"error": "sandbox instruction or memory limit" if "fuel" in str(exc) else "sandbox trap"}
        try:
            out = json.loads(output.decode().splitlines()[-1])
            if "error" in out: return {"error":str(out["error"])[:300]}
            return {"cost": evaluation.replay_cost(instance, out["actions"])}
        except (ValueError, KeyError, TypeError, IndexError, OverflowError):
            return {"error":"Sandbox produced an invalid decision trace"}
