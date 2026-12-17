"""Route SkillOpt's native optimizer messages through the common, audited gateway."""
from collections import Counter
from contextlib import contextmanager
import hashlib
import json
import re
import threading
from unittest.mock import patch


_trainer_lock = threading.Lock()


class _GatewayInterruption(BaseException):
    """Pass through upstream fallback handlers that catch ordinary model exceptions."""


class OptimizerBridge:
    def __init__(self, directory, client, output_limit):
        self.directory = directory
        self.client = client
        self.output_limit = output_limit
        self.step = 0
        self.calls = Counter()
        self.lock = threading.Lock()

    def chat(self, messages, max_completion_tokens, retries, stage, *, role, tools=None,
             tool_choice=None, return_message=False, deployment=None, timeout=None):
        from skillopt.model import openai_compatible_backend as backend

        if role != "optimizer" or return_message or tools:
            raise _GatewayInterruption("Unexpected native model role or tool request")
        budget = min(max_completion_tokens, self.output_limit)
        digest = hashlib.sha256(json.dumps([messages, budget], sort_keys=True,
                                           ensure_ascii=False).encode()).hexdigest()
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", stage):
            raise _GatewayInterruption("Unexpected native optimizer stage")
        with self.lock:
            key = (self.step, stage, digest)
            self.calls[key] += 1
            ordinal = self.calls[key]
        call = self.directory / f"step_{self.step:04d}" / stage / f"{digest}-{ordinal}.json"
        call.parent.mkdir(parents=True, exist_ok=True)
        try:
            response = self.client.chat(messages, None, call, max_tokens=budget)
            content = response["choices"][0]["message"].get("content") or ""
            usage = response["usage"]
            prompt = int(usage["prompt_tokens"])
            completion = int(usage["completion_tokens"])
        except Exception as exc:
            raise _GatewayInterruption(f"Optimizer call interrupted at {call}") from exc
        backend.tracker.record(stage, prompt, completion)
        return content, {"prompt_tokens": prompt, "completion_tokens": completion,
                         "total_tokens": prompt + completion}


@contextmanager
def native_gateway(directory, client, output_limit):
    """SkillOpt selects its model backend globally. Scope it to one trainer at a time."""
    from skillopt import model
    from skillopt.model import openai_compatible_backend as backend
    from skillopt.model.common import TokenTracker

    with _trainer_lock:
        previous = model.get_optimizer_backend(), model.get_target_backend()
        bridge = OptimizerBridge(directory, client, output_limit)
        try:
            with patch.object(backend, "_chat_messages_impl", bridge.chat), \
                 patch.object(backend, "tracker", TokenTracker()):
                yield bridge
        except _GatewayInterruption as exc:
            raise RuntimeError(str(exc)) from (exc.__cause__ or exc)
        finally:
            model.set_optimizer_backend(previous[0])
            model.set_target_backend(previous[1])
