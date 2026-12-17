"""Regression checks for design-only evidence and retained draft reporting."""
from copy import deepcopy
import json
from statistics import fmean
import unittest

from skill_s.experience_cards import build_cards, render_cards


def draft(coefficient, gaps):
    return {"source": f"def rank(distance, load):\n    return distance + {coefficient} * load",
            "loss": None if None in gaps else fmean(gaps),
            "feedback": "ValueError: test failure" if None in gaps else "ignored feedback",
            "gaps": gaps}


def runs():
    trials = [draft(1, [0.0]*16), draft(3, [2.0]*16), draft(2, [-4]*8 + [3]*4 + [0]*4)]
    row = {"design_trials": trials, "selection_gaps": [987654321]*32, "selection_error": "SENTINEL"}
    return {f: [deepcopy(row) for _ in range(3)] for f in ("tsp", "cvrp")}


class CardTests(unittest.TestCase):
    def test_six_cards_and_design_only(self):
        r = runs()
        cards = build_cards(r)
        self.assertEqual([(c["family"], c["search"]) for c in cards],
                         [(f, i) for f in ("tsp","cvrp") for i in range(1,4)])
        r["cvrp"][2].update(selection_gaps=None, source="SENTINEL2", selection_error="SENTINEL3")
        self.assertEqual(cards, build_cards(r))
        c = cards[0]
        self.assertEqual(c["retained_draft"], 3)
        self.assertEqual(c["largest_retained_gaps"], [[9,3],[10,3]])
        self.assertEqual((c["comparison"]["lower"], c["comparison"]["higher"], c["comparison"]["tied"]),
                         (8,4,4))
        text = render_cards(json.loads(json.dumps(cards)))
        self.assertIn("distance + 2 * load", text)
        self.assertNotIn("SENTINEL", text)
        self.assertNotIn("987654321", text)

    def test_tie_keeps_first_and_noisy_draft_is_explicit(self):
        r = runs()
        r["tsp"][0]["design_trials"] = [draft(1,[0]*16), draft(2,[None]*16), draft(3,[0]*16)]
        c = build_cards(r)[0]
        self.assertEqual(c["retained_draft"], 1)
        self.assertEqual(c["comparison"]["tied"], 16)
        self.assertEqual(c["comparison"]["after_draft"], 3)

    def test_invalid_first_draft_and_all_invalid(self):
        r = runs()
        invalid = draft(1,[1]*4 + [None]*12)
        invalid["source"] = "def broken(:"
        invalid["feedback"] = "X"*1000
        r["tsp"][0]["design_trials"] = [invalid, invalid, draft(4,[1]*16)]
        r["cvrp"][1]["design_trials"] = [invalid]*3
        cards = build_cards(r)
        self.assertEqual(cards[0]["comparison"]["before_draft"], 1)
        self.assertEqual(cards[0]["retained_draft"], 3)
        self.assertNotIn("lower", cards[0]["comparison"])
        self.assertEqual(cards[4]["retained_draft"], None)
        self.assertIn("No draft was valid", render_cards(cards))
        self.assertIn("4/16", render_cards(cards))
        self.assertIn("…", render_cards(cards))
        self.assertNotIn("X"*100, render_cards(cards))

    def test_wrong_source_shape_rejected(self):
        r = runs()
        r["tsp"][0]["design_trials"][0]["gaps"].append(0)
        with self.assertRaises(ValueError):
            build_cards(r)
        del r["cvrp"]
        with self.assertRaises(ValueError):
            build_cards(r)


if __name__ == "__main__":
    unittest.main()
