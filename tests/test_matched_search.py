"""Verify that experience cards change only outer proposals and stay with their owner."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from skill_s import matched_search as search


class FixtureClient:
    def __init__(self):
        self.prompts = {}

    def model(self, prompt, path, kind):
        self.prompts[path.name, str(path.parent)] = (kind, prompt)
        if kind == 'skill':
            return '\n'.join(f'{h}\nExample {path.parent.name}.' for h in search.HEADINGS)
        turn = int(path.name.split('-')[1])
        return f'def select_next_node(*args):\n    return {turn}'


def execute(source, cases):
    # This fixture reads the known fixture turn number and never executes model code.
    cost = 4 - int(source.rsplit(' ', 1)[1])
    return [{'cost': cost} for _ in cases]


class MatchedCardTests(unittest.TestCase):
    def test_outer_only_evidence_and_mode_specific_resume(self):
        cases = {split: {f: list(range(n)) for f in search.SOURCE_FAMILIES}
                 for split, n in [('design', 16), ('selection', 32)]}
        refs = {split: {f: [4] * len(items) for f, items in families.items()}
                for split, families in cases.items()}
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            stack.enter_context(patch.object(search, 'POPULATION', 2))
            stack.enter_context(patch.object(search, 'GENERATIONS', 1))
            for enabled in (False, True):
                root = Path(tmp).resolve()/str(enabled)
                client = FixtureClient()
                slots = search.train(root, client, cases, refs, 202612051, workers=1,
                                     execute=execute, experience_cards=enabled)
                self.assertEqual(len(slots), 2)
                for member_file in sorted(root.glob('members/*/member.json')):
                    member = json.loads(member_file.read_text())
                    self.assertEqual(len(member.get('experience_cards', [])), 6 if enabled else 0)
                    parent_count = len(member['parents'])
                    prompt = client.prompts['proposal.json', str(member_file.parent)][1]
                    self.assertEqual(prompt.count('TSP search 1 |'), parent_count if enabled else 0)
                    self.assertEqual(prompt.count('CVRP search 3 |'), parent_count if enabled else 0)
                for kind, prompt in client.prompts.values():
                    if kind == 'heuristic':
                        self.assertNotIn('TSP search 1 |', prompt)
                self.assertTrue(all(set(slot) == {'id', 'skill'} for slot in slots))
                with self.assertRaisesRegex(ValueError, 'inputs or lineage changed'):
                    search.train(root, client, cases, refs, 202612051, workers=1,
                                 execute=execute, experience_cards=not enabled)


if __name__ == '__main__':
    unittest.main()
