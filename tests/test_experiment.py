"""Offline checks. All executable sources in this file are fixed test fixtures."""
import contextlib
import inspect
import io
import json
from pathlib import Path
import tempfile
from subprocess import CompletedProcess
import unittest

from skill_s import worker
from skill_s.backends import DockerEvaluator
from skill_s.evaluation import ENTRY, REFERENCES, objective, replay_cost
from skill_s.experiment import datasets, run_search
from skill_s.outer import FAMILIES, HEADINGS, Member, report, survivors
from unittest.mock import patch


class SkillSearchTests(unittest.TestCase):
    def test_complementary_survivors(self):
        def member(name, values):
            return Member(name, name, "init", [], {}, {f: values for f in FAMILIES})
        a = member("A", [2.0, 4.0])
        near_duplicate = member("A2", [1.9, 4.2])
        specialist = member("B", [12.0, 1.0])
        self.assertEqual([m.id for m in survivors([a, near_duplicate, specialist], 2)], ["A", "B"])
        scores = report({m.id: m.gaps for m in [a, specialist]})
        self.assertEqual(scores["mean_gap"], 1.5)
        self.assertEqual([r["winner"] for r in scores["tsp"]["instances"]], ["A", "B"])

    def test_family_weights_and_failure(self):
        p = {"tsp": [0.0], "cvrp": [3.0, 3.0], "bp": [6.0, 6.0]}
        self.assertEqual(report({"a": p})["mean_gap"], 3)
        p["bp"][1] = None
        self.assertIsNone(report({"a": p})["mean_gap"])

    def test_route_and_packing_contracts(self):
        tsp = {"family":"tsp", "coordinates":[(0, 0), (3, 0), (0, 4)]}
        self.assertEqual(objective(tsp, REFERENCES["tsp"]), 12)
        cvrp = dict(tsp, family="cvrp", capacity=5, demands=[0, 3, 3])
        self.assertEqual(replay_cost(cvrp, [1, 2]), 14)  # automatic reload
        self.assertEqual(replay_cost(dict(cvrp, capacity=6), [1, 0, 2]), 14)
        bp = {"family":"bp", "capacity":10, "items":[6, 4, 7]}
        self.assertEqual(objective(bp, REFERENCES["bp"]), 2)
        for instance, trace in [(bp,[0, 2, 0]), (cvrp,[0, 2]), (tsp,[1, 1]), (tsp,[1]), (tsp,[1, 2, 2])]:
            with self.assertRaises(ValueError):
                replay_cost(instance, trace)

    def test_host_scores_only_valid_traces(self):
        # Stub the container transport, exercise the actual host adapter.
        case = {"family": "bp", "capacity": 10, "items": [6, 4, 7]}
        def fake_docker(cmd, **kwargs):
            rows = [{"actions": [0, 0, 0], "cost": -99}, {"actions": [20]}, {"error": "bad"}]
            return CompletedProcess(cmd, 0, json.dumps(rows), "")
        with patch("skill_s.backends.shutil.which", return_value="/bin/docker"), \
                patch("skill_s.backends.subprocess.run", side_effect=fake_docker):
            execute = DockerEvaluator("python:3.11-slim", 60)
            rows = execute("test input", [case, case, case])
        self.assertEqual(rows[0], {"cost": 2})
        self.assertIn("error", rows[1])
        self.assertEqual(rows[2], {"error": "bad"})

    def test_seeded_end_to_end_and_resume(self):
        cfg = json.loads((Path(__file__).resolve().parents[1] / "configs/smoke.json").read_text())
        data = datasets(cfg)
        split_seeds = [{i["seed"] for rows in split.values() for i in rows} for split in data.values()]
        self.assertEqual(len(set.union(*split_seeds)), sum(map(len, split_seeds)))
        counters = {"skills": 0, "designs": 0, "test": 0}
        sources = {f: inspect.getsource(fn).replace(fn.__name__, ENTRY[f], 1) for f,fn in REFERENCES.items()}

        def model(prompt):
            if prompt.startswith("Task\n"):
                counters["designs"] += 1
                if "capacity_left" in prompt:
                    return sources["cvrp"]
                if "score(item, bins)" in prompt:
                    return sources["bp"]
                return sources["tsp"]
            counters["skills"] += 1
            return "\n".join(f"{h}\nSample guidance {counters['skills']}." for h in HEADINGS)

        def score(source, instances):
            self.assertIn(source, sources.values())
            if instances[0]["seed"] in split_seeds[2]:
                self.assertEqual(counters["skills"], 4)
                counters["test"] += len(instances)
            body = json.dumps({"source": source, "instances": instances})
            output = io.StringIO()
            with patch("sys.stdin", io.StringIO(body)), contextlib.redirect_stdout(output):
                worker.main()
            return [{"cost": replay_cost(i, r["actions"])}
                    for i, r in zip(instances, json.loads(output.getvalue()), strict=True)]

        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmp)
            calls = 0
            def interrupted(prompt):
                nonlocal calls
                calls += 1
                if calls == 8:
                    raise RuntimeError("simulated interruption after first candidate")
                return model(prompt)
            with self.assertRaisesRegex(RuntimeError, "simulated interruption"):
                run_search(cfg, root, interrupted, score, "fixture")
            result = run_search(cfg, root, model, score, "fixture")
            self.assertEqual(counters, {"skills":4,"designs":24,"test":40})
            self.assertEqual(result["best_of_set"]["mean_gap"], 0)
            ops = [json.loads(p.read_text())["member"]["operator"] for p in sorted(root.glob("g001*.json"))]
            self.assertEqual(ops, ["CS","LS"])
            def unexpected(*args): self.fail("completed run re-evaluated")
            self.assertEqual(result, run_search(cfg, root, unexpected, unexpected, "fixture"))


if __name__ == "__main__":
    unittest.main()
