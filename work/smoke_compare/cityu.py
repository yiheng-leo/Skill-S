"""One local gateway for both methods, with shared concurrency and resumable paid calls."""
from collections import Counter
import hashlib
import http.client
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'real_run'))
from backend import Backend, MODEL, HOST, SYSTEM, _lock_file, now, retry_delay, strip_fence
from skill_s.experiment import save

LIMITS = {'train': 30_000_000, 'readout': 10_000_000}
OUTPUT_LIMIT = 5500
SKILL_SYSTEM = 'Write a compact Markdown design skill for the tasks explicitly supplied. Follow the requested headings.'
class Gateway(Backend):
    def __init__(self, root):
        super().__init__(root, max_network=4)
        self.ledger_lock = threading.RLock()
        self.spent = Counter()
        self.reserved = Counter()
        self.stats = {}
        self.halt = threading.Event()
        log = self.run_dir/'usage.jsonl'
        if log.exists():
            for line in log.read_text().splitlines():
                self._count(json.loads(line))

    def _count(self, row):
        arm = row['arm']
        total = row['input_tokens'] + row['output_tokens']
        self.spent[arm] += total
        self.stats.setdefault(arm, Counter()).update(calls=1, input_tokens=row['input_tokens'],
                                                   output_tokens=row['output_tokens'])

    def request(self, payload, path, kind, arm):
        path = Path(path).resolve()
        rel = str(path.relative_to(self.run_dir))
        path.parent.mkdir(parents=True,exist_ok=True)
        encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
        sig = hashlib.sha256(encoded).hexdigest()
        if any(k.encode() in encoded for k in self.keys):
            raise RuntimeError('Unexpected credential material in a request.')
        lock = self.run_dir/'.call-locks'/hashlib.sha256(rel.encode()).hexdigest()
        with _lock_file(lock):
            if path.exists():
                old=json.loads(path.read_text())
                if old['signature']!=sig or old['arm']!=arm: raise ValueError(f'Changed cached request at {rel}')
                return old['completion']
            with self.gate:
                if self.halt.is_set(): raise RuntimeError('Experiment stopped after a service error.')
                reservation = len(encoded)+payload['max_tokens']+64
                phase=arm.rsplit('/',1)[-1]
                with self.ledger_lock:
                    if self.spent[arm]+self.reserved[arm]+reservation>LIMITS[phase]:
                        raise RuntimeError(f'Registered token ceiling reached for {arm}')
                    self.reserved[arm]+=reservation
                try:
                    return self._send(payload,encoded,path,rel,kind,arm,sig)
                finally:
                    with self.ledger_lock: self.reserved[arm]-=reservation

    def _send(self,payload,body,path,rel,kind,arm,sig):
        for attempt in range(18):
            slot=self._slot()
            try: status,after,raw=self._post(body,slot)
            except (OSError,http.client.HTTPException) as e:
                self._log('provider_events.jsonl',dict(path=rel,event='transport',error=type(e).__name__,slot=slot+1))
                time.sleep(min(15,1+attempt*2))
                continue
            if status!=200:
                msg=raw.decode(errors='replace').lower()
                quota=any(w in msg for w in ('budget','insufficient_quota','quota exceeded','exceeded your current quota'))
                if status in (401,402,403) or (quota and status==429) or (status==422 and 'budget has been exceeded' in msg):
                    self._backoff(slot, float('inf'))
                    event='credential budget exhausted' if quota else 'credential unavailable'
                elif status in (408,425,429,500,502,503,504):
                    self._backoff(slot,retry_delay(after,min(45,2**min(6,attempt+1))))
                    event='retry'
                else:
                    info=''
                    try:
                        item=json.loads(raw).get('error',{})
                        info=str(item.get('message',''))[:350] if isinstance(item,dict) else ''
                        for k in self.keys: info=info.replace(k,'[redacted]')
                    except ValueError: pass
                    raise RuntimeError(f'CityU rejected {rel}: HTTP {status} {info}')
                self._log('provider_events.jsonl',dict(path=rel,http=status,event=event,slot=slot+1))
                continue
            obj=json.loads(raw)
            if any(k.encode() in raw for k in self.keys): raise ValueError('Credential material in reply.')
            usage=obj.get('usage',{})
            if not isinstance(usage.get('prompt_tokens'),int) or not isinstance(usage.get('completion_tokens'),int):
                raise RuntimeError('Provider returned no auditable token counts.')
            stat=dict(arm=arm,path=rel,kind=kind,input_tokens=usage['prompt_tokens'],output_tokens=usage['completion_tokens'])
            with self.ledger_lock:
                self._log('usage.jsonl',stat)
                self._count(stat)
            if not obj.get('choices') or not isinstance(obj['choices'][0].get('message'),dict):
                raise ValueError(f'Malformed CityU completion at {rel}')
            save(path,{'signature':sig,'arm':arm,'request':payload,'completion':obj})
            return obj
        raise RuntimeError(f'CityU service retries exhausted at {rel}')

class Client:
    def __init__(self,gateway,repeat,method,phase):
        self.gateway=gateway
        self.arm='/'.join([repeat,method,phase])

    def chat(self,messages,tools,path,**kwargs):
        params={k:v for k,v in kwargs.items() if k in ('tool_choice','temperature','top_p') and v is not None}
        budget=min(OUTPUT_LIMIT, int(kwargs.get('max_tokens') or OUTPUT_LIMIT))
        req=dict(model=MODEL,messages=messages,max_tokens=budget,**params)
        if tools: req['tools']=tools
        return self.gateway.request(req,path,'native-agent',self.arm)

    def model(self,prompt,path,kind='heuristic'):
        system=SKILL_SYSTEM if kind=='skill' else SYSTEM['heuristic']
        req={'model':MODEL,'messages':[{'role':'system','content':system},{'role':'user','content':prompt}],
             'max_tokens':OUTPUT_LIMIT}
        result=self.gateway.request(req,path,kind,self.arm)
        return strip_fence(result['choices'][0]['message'].get('content') or '')
