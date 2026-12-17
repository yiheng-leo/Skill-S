"""Container entry point. Generated Python must only be run inside the isolated worker."""
import contextlib
import json
import sys

from .evaluation import ENTRY, objective


def main():
    request = json.load(sys.stdin)
    rows = []
    with open("/dev/null", "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        try:
            code = compile(request["source"], "<heuristic>", "exec")
            for instance in request["instances"]:
                try:
                    scope = {"__name__": "candidate"}
                    exec(code, scope)
                    actions = []
                    objective(instance, scope[ENTRY[instance["family"]]], record=actions)
                    rows.append({"actions": actions})
                except Exception as exc:
                    rows.append({"error": f"{type(exc).__name__}: {str(exc)[:300]}"})
        except (ValueError, SyntaxError) as exc:
            rows = [{"error": str(exc)[:300]} for _ in request["instances"]]
    json.dump(rows, sys.stdout, allow_nan=False)


if __name__ == "__main__":
    main()
