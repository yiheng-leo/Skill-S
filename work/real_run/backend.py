"""Recoverable CityU requests and a single bounded CPython-WASI evaluator."""
import ast
import contextlib
import datetime
import email.utils
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import ssl
import sys
import threading
import time
from urllib.parse import urlsplit
from urllib.request import getproxies

WORK = Path(__file__).resolve().parent.parent
REPO = WORK.parent
sys.path[:0] = [str(REPO / 'src'), str(WORK)]

from skill_s.backends import strip_fence
from skill_s.experiment import save
from wasm_node import NodeWasiEvaluator

MODEL = 'CS/DeepSeek-V4-Flash-FP8'
HOST = 'llm.cs.cityu.edu.hk'
SYSTEM = {
    'skill': 'Keep the skill compact (about 160 words); give operational advice for all three tasks.',
    'heuristic': 'Keep code compact, deterministic and self-contained. Prefer ordinary Python lists, loops and arithmetic. The evaluator has a limited standard library. When revising a valid heuristic, propose a substantive but focused change.'
}
_local_worker = None
_evaluator_gate = threading.Semaphore(1)

def worker(source, batch):
    global _local_worker
    batch = list(batch)
    results = []
    with _evaluator_gate:
        if _local_worker is None:
            _local_worker = NodeWasiEvaluator()
        for start in range(0, len(batch), 16):
            results.extend(_local_worker(source, batch[start:start + 16]))
    return results

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')

def retry_delay(header, default):
    if header:
        try:
            return max(0, float(header))
        except (ValueError, OverflowError):
            try:
                return max(0, email.utils.parsedate_to_datetime(header).timestamp() - time.time())
            except (ValueError, TypeError, OverflowError, OSError):
                pass
    return default

def _credentials():
    """Resolve credentials at call time only. Credentials stay outside the repository."""
    value = os.environ.get("CITYU_API_KEYS") or os.environ.get("CITYU_API_KEY", "")
    keys = [part.strip() for part in value.replace(",", "\n").splitlines() if part.strip()]
    if keys:
        return list(dict.fromkeys(keys))
    location = os.environ.get("CITYU_KEYS_FILE")
    if not location:
        raise RuntimeError("Set CITYU_API_KEY, CITYU_API_KEYS or CITYU_KEYS_FILE for model calls.")
    try:
        keywords = ast.parse('f(' + Path(location).expanduser().read_text(encoding='utf-8') + ')', mode='eval').body.keywords
        data = {k.arg: ast.literal_eval(k.value) for k in keywords}
        keys = data['key']
        if data['host'] != HOST or not isinstance(keys, list) or not keys or not all(isinstance(k, str) and k for k in keys):
            raise ValueError('Unexpected credential file structure')
    except (OSError, SyntaxError, KeyError, ValueError, AttributeError, TypeError):
        raise RuntimeError('Unable to load CityU credential file in the expected format.') from None
    return list(dict.fromkeys(keys))

@contextlib.contextmanager
def _lock_file(path):
    with path.open('a') as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        yield

class Backend:
    def __init__(self, run_dir, max_network=4):
        self.run_dir = Path(run_dir).resolve()
        (self.run_dir / '.call-locks').mkdir(parents=True, exist_ok=True)
        self.max_network = max_network
        self.gate = threading.BoundedSemaphore(max_network)
        self.mutex = threading.Lock()
        self.local = threading.local()
        self.keys = _credentials()
        self.available_at = [0.] * len(self.keys)
        self.next_slot = 0
        self.tls = ssl.create_default_context()
        self.tls.maximum_version = ssl.TLSVersion.TLSv1_2

    def _slot(self):
        while True:
            with self.mutex:
                t = time.monotonic()
                for offset in range(len(self.keys)):
                    i = (self.next_slot + offset) % len(self.keys)
                    if self.available_at[i] <= t:
                        self.next_slot = (i + 1) % len(self.keys)
                        return i
                next_time = min(self.available_at)
            if next_time == float('inf'):
                raise RuntimeError('CityU rejected all configured credentials for authorization or budget.')
            time.sleep(max(.05, min(30, next_time - t)))

    def _backoff(self, idx, delay):
        with self.mutex:
            self.available_at[idx] = max(self.available_at[idx], time.monotonic() + delay)

    def _post(self, body, idx):
        conn = getattr(self.local, 'connection', None)
        if conn is None:
            proxy = getproxies().get('https')
            if proxy:
                p = urlsplit(proxy)
                conn = http.client.HTTPSConnection(p.hostname, p.port, context=self.tls, timeout=180)
                conn.set_tunnel(HOST, 443)
            else:
                conn = http.client.HTTPSConnection(HOST, 443, context=self.tls, timeout=180)
            self.local.connection = conn
        try:
            conn.request('POST', '/v1/chat/completions', body=body, headers={
                'Authorization': 'Bearer ' + self.keys[idx],
                'Content-Type': 'application/json',
                'Connection': 'keep-alive',
            })
            response = conn.getresponse()
            return response.status, response.getheader('Retry-After'), response.read()
        except (OSError, http.client.HTTPException):
            conn.close()
            self.local.connection = None
            raise

    def _log(self, filename, row):
        path = self.run_dir / filename
        with path.open('a', encoding='utf8') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            f.write(json.dumps({'at': now(), **row}, separators=(',', ':')) + '\n')
            f.flush()

    def model(self, prompt, path, kind='heuristic'):
        path = Path(path)
        if not path.is_absolute():
            path = self.run_dir / path
        path = path.resolve()
        rel = str(path.relative_to(self.run_dir))
        path.parent.mkdir(parents=True, exist_ok=True)
        kind = 'skill' if kind in ('skill', 'proposal', 'repair_skill') else kind
        system = SYSTEM[kind]
        signature = hashlib.sha256(json.dumps([MODEL, system, prompt], ensure_ascii=False).encode()).hexdigest()
        lock = self.run_dir / '.call-locks' / hashlib.sha256(rel.encode()).hexdigest()
        with _lock_file(lock):
            if path.exists():
                old = json.loads(path.read_text())
                if old['request_sha256'] != signature:
                    raise RuntimeError(f'Cached request differs at {rel}')
                return old['response']
            with self.gate:
                return self._complete(prompt, path, rel, kind, signature)

    def _complete(self, prompt, path, rel, kind, signature):
        start = time.monotonic()
        max_tokens = 4500
        for attempt in range(14):
            slot = self._slot()
            payload = {'model': MODEL, 'messages': [
                {'role': 'system', 'content': SYSTEM[kind]}, {'role': 'user', 'content': prompt}
            ], 'max_tokens': max_tokens}
            try:
                status, retry_after, raw = self._post(json.dumps(payload).encode(), slot)
            except (OSError, http.client.HTTPException):
                self._log('provider_events.jsonl', {'path': rel, 'action': 'transport retry', 'slot': slot + 1})
                time.sleep(min(8, .5 * 2**attempt))
                continue
            if status != 200:
                text = raw.decode(errors='replace').lower()
                exhausted = status == 429 and any(w in text for w in ('budget', 'insufficient_quota', 'quota exceeded', 'exceeded your current quota'))
                if status in (401, 403) or exhausted:
                    self._backoff(slot, float('inf'))
                    action = 'credential unavailable'
                elif status in (408, 425, 429, 500, 502, 503, 504):
                    self._backoff(slot, retry_delay(retry_after, min(45, 2**min(attempt+1,6))))
                    action = 'retry'
                else:
                    raise RuntimeError(f'CityU rejected request at {rel} (HTTP {status}).')
                self._log('provider_events.jsonl', {'path': rel, 'http': status, 'action': action, 'slot': slot+1})
                continue
            try:
                data = json.loads(raw)
                choice = data['choices'][0]
                answer = strip_fence(choice['message'].get('content') or '')
                if not answer or choice.get('finish_reason') == 'length':
                    raise ValueError
            except (KeyError, IndexError, TypeError, ValueError, AttributeError):
                self._log('provider_events.jsonl', {'path': rel, 'action': 'empty or incomplete response'})
                max_tokens = min(max_tokens + 1250, 7000)
                continue
            if any(k in answer for k in self.keys):
                raise RuntimeError('CityU returned credential material; response was discarded.')
            stats = {'at': now(), 'path': rel, 'kind': kind, 'model': MODEL,
                     'elapsed_s': round(time.monotonic()-start, 2), 'usage': data.get('usage'),
                     'request_sha256': signature, 'key_slot': slot+1}
            save(path, {**stats, 'prompt': prompt, 'response': answer})
            self._log('model_calls.jsonl', stats)
            print(f'{now()} received {kind} {rel}', flush=True)
            return answer
        raise RuntimeError(f'CityU retries exhausted at {rel}; completed responses are saved.')
