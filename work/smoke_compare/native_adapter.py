"""Bridge the original AlgoEvo tools to the shared bounded routing/packing evaluator."""
import ast
import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path
from statistics import fmean

BASE = Path(os.environ.get('SKILLS_RESEARCH_ROOT', str(Path(__file__).resolve().parents[2])))
ORIGINAL = Path(os.environ.get('SKILL_S_REFERENCES', BASE / 'references')) / 'AlgoSkill'
VENDOR = ORIGINAL / 'vendor' / 'AlgoEvo_anonymous'
sys.path[:0] = [str(VENDOR), str(ORIGINAL), str(BASE / 'src')]

from algoevo.evaluator import BudgetExhausted, EvalResult, Evaluator
from algoevo.llm import CallRecord, UsageStats
from algoevo.verifier import VerifyResult
from skill_s.evaluation import gap
from skill_s.experiment import save


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


class NativeClient:
    """Use the same authenticated, cached provider as the other arm."""
    def __init__(self, client, directory):
        self.client = client
        self.directory = directory
        self.usage = UsageStats()
        self.index = 0
        self.failure = None

    def chat(self, messages, tools=None, max_tokens=4096, role=''):
        self.index += 1
        fingerprint = digest([messages, tools, role])
        path = self.directory / f'call-{self.index:04}-{fingerprint[:16]}.json'
        start = time.monotonic()
        if self.failure is not None:
            raise RuntimeError('Earlier native provider call failed') from self.failure
        try:
            resp = self.client.chat(messages, tools, path, max_tokens=max_tokens)
        except Exception as exc:
            self.failure = exc
            raise
        msg = resp['choices'][0]['message']
        calls = [{'id': tc['id'], 'name': tc['function']['name'],
                  'arguments': tc['function'].get('arguments') or '{}'}
                 for tc in msg.get('tool_calls') or []]
        usage = resp.get('usage') or {}
        self.usage.record(str(resp.get('model', 'configured CityU backbone')),
                          CallRecord(ts=time.time(), role=role or 'design',
                                     latency_sec=time.monotonic()-start,
                                     prompt_tokens=usage.get('prompt_tokens', 0) or 0,
                                     completion_tokens=usage.get('completion_tokens', 0) or 0))
        return {'content': msg.get('content') or '', 'tool_calls': calls,
                'reasoning': msg.get('reasoning_content') or ''}


class StaticVerifier:
    """Never import or execute the model's file on the host."""
    def verify(self, unit_name, code):
        check = VerifyResult()
        try:
            tree = ast.parse(code)
            if not any(isinstance(n, ast.FunctionDef) and n.name == unit_name for n in tree.body):
                check.add(f'Expected def {unit_name}(...).')
        except (SyntaxError, ValueError, RecursionError) as exc:
            check.add(str(exc)[:160])
        check.ok()
        return check


class ReplayAudit:
    """WASI returns action traces. The common worker replays each trace on the host."""
    enabled = True

    def __init__(self, records):
        self.records = records

    def cross_check(self, generated=0, charged=0, probes=0):
        rows = self.records
        designs = [r for r in rows if r['kind'] in ('baseline', 'candidate', 'rejected')]
        problems = []
        if len(designs) != generated or len(designs) != charged:
            problems.append('Candidate submissions and recorded evaluator entries disagree.')
        measured_probes = sum(r['kind'] == 'probe' for r in rows)
        if measured_probes != probes:
            problems.append('Probe counts disagree.')
        return {'enabled': True, 'method': 'bounded WASI decisions with trusted action replay',
                'layers': {'generation': generated, 'entry_point': charged,
                           'entry_point_probes': probes,
                           'scored_cases': sum(len(r.get('gaps', ())) for r in rows)},
                'entry_point_invocations': len(rows), 'reportable': not problems,
                'violations': problems, 'verdict': 'consistent' if not problems else 'inconsistent'}


class WasmTrials(Evaluator):
    """All native evaluation/commit and diagnostic paths terminate here."""
    def __init__(self, original, unit, filename, cases, refs, directory, worker):
        self.__dict__.update(original.__dict__)
        self.unit = unit
        self.filename = filename
        self.cases = cases
        self.refs = refs
        if not cases or len(refs) != len(cases) or any(r <= 0 for r in refs):
            raise ValueError('Invalid cases or normalization costs.')
        self.directory = directory
        self.worker = worker
        self.records = []
        self.audit = ReplayAudit(self.records)
        self.is_baseline = True
        self.failure = None
        self.by_source = {}
        self.probe_budget = 2

    def _record(self, source, kind, values, error, tier, replayed):
        score = None if error else fmean(values)
        row = {'source': source, 'source_sha256': digest(source), 'kind': kind,
               'gaps': values, 'error': error, 'score': score, 'worker_executed': replayed}
        self.records.append(row)
        path = self.directory / 'trials'
        path.mkdir(exist_ok=True)
        save(path / f'{len(self.records):03}.json', row)
        return EvalResult(score=score if score is not None else math.inf,
                          objectives=[] if score is None else [score],
                          valid=score is not None, tier=tier, charged=tier != 0)

    def reject(self, source, why):
        self._charge(1)
        return self._record(source, 'rejected', [], why, 1, False)

    def evaluate(self, tier=1, charge=True):
        return self.evaluate_variant(self.unit, self.filename.read_text(), tier=tier, charge=charge)

    def evaluate_variant(self, unit_name, code, tier=1, charge=True):
        if unit_name != self.unit:
            raise ValueError('Unknown unit')
        if tier == 0:
            # Neutral/proposed probes may only reuse already-observed scores. A new
            # source needs an explicit charged evaluation before it can be probed.
            if code not in self.by_source or self.tier0_count >= self.probe_budget:
                raise BudgetExhausted('No cached probe result; evaluate a candidate to measure it.')
            self._charge(0)
            values, error = self.by_source[code]
            return self._record(code, 'probe', values, error, 0, False)
        self._charge(tier)
        try:
            rows = self.worker(code, self.cases)
        except Exception as exc:
            self.failure = exc
            raise
        values = [None if 'error' in r else gap(r['cost'], ref)
                  for r, ref in zip(rows, self.refs, strict=True)]
        error = next((str(r['error']) for r in rows if 'error' in r), None)
        if any(x is not None and not math.isfinite(x) for x in values):
            raise RuntimeError('Nonfinite cost from trusted evaluator')
        self.by_source[code] = values, error
        kind = 'baseline' if self.is_baseline else 'candidate'
        self.is_baseline = False
        return self._record(code, kind, values, error, tier, True)
