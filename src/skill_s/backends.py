"""Model access and bounded execution of generated heuristic code."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from urllib import error, request
import uuid

from .evaluation import replay_cost


def strip_fence(s):
    lines = s.strip().splitlines()
    if len(lines) >= 2 and lines[0].startswith("```") and lines[-1].strip() == "```":
        lines = lines[1:-1]
    return "\n".join(lines).strip()


class ChatModel:
    def __init__(self):
        self.model = os.environ.get("OPENAI_MODEL")
        self.key = os.environ.get("OPENAI_API_KEY")
        self.url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        if not self.model or not self.key:
            raise RuntimeError("Set OPENAI_MODEL and OPENAI_API_KEY for the chosen provider.")

    def __call__(self, prompt):
        body = {"model": self.model, "messages": [{"role": "user", "content": prompt}]}
        req = request.Request(self.url + "/chat/completions", data=json.dumps(body).encode(),
                              headers={"Content-Type": "application/json",
                                       "Authorization": f"Bearer {self.key}"})
        try:
            with request.urlopen(req, timeout=180) as response:
                data = json.load(response)
        except error.HTTPError as exc:
            raise RuntimeError(f"Model request failed (HTTP {exc.code}).") from exc
        content = data["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("Model returned no text.")
        return strip_fence(content)


class DockerEvaluator:
    def __init__(self, image, timeout):
        self.image = image
        self.timeout = timeout
        if not shutil.which("docker"):
            raise RuntimeError("Install Docker to execute generated Python.")
        check = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"],
                               capture_output=True, timeout=30)
        if check.returncode:
            raise RuntimeError("Docker is installed but its daemon is unavailable. Start Docker first.")
        check = subprocess.run(["docker", "image", "inspect", image], capture_output=True, timeout=30)
        if check.returncode:
            raise RuntimeError(f"Worker image is missing. Pull {image} before the run.")

    def __call__(self, source, instances):
        try:
            return self._batch(source, instances)
        except InvalidBatch as exc:
            # One hanging candidate on one case must not erase other cases' scores.
            if len(instances) == 1:
                return [{"error": str(exc)}]
            mid = len(instances) // 2
            return self(source, instances[:mid]) + self(source, instances[mid:])

    def _batch(self, source, instances):
        name = "skill-s-" + uuid.uuid4().hex
        package = Path(__file__).resolve().parent
        cmd = ["docker", "run", "--rm", "-i", "--name", name, "--pull=never",
               "--network=none", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
               "--user=65534:65534", "--memory=256m", "--pids-limit=32", "--cpus=1",
               "--mount", f"type=bind,source={package},target=/app/skill_s,readonly",
               "--entrypoint", "python", self.image, "-I", "-B", "-S", "-c",
               "import sys;sys.path.insert(0,'/app');from skill_s.worker import main;main()"]
        try:
            run = subprocess.run(cmd, input=json.dumps({"source": source, "instances": instances}),
                                 capture_output=True, text=True, timeout=self.timeout)
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=30)
            raise InvalidBatch("worker timed out") from None
        if run.returncode in (125, 126, 127) or (run.returncode and "daemon" in run.stderr.lower()):
            raise RuntimeError(f"Worker infrastructure failed: {run.stderr[:300]}")
        if run.returncode:
            raise InvalidBatch(f"worker exited with status {run.returncode}")
        try:
            rows = json.loads(run.stdout)
            if len(rows) != len(instances) or not isinstance(rows, list):
                raise ValueError
        except (ValueError, TypeError):
            raise InvalidBatch("invalid worker response") from None
        results = []
        for instance, row in zip(instances, rows, strict=True):
            if not isinstance(row, dict):
                results.append({"error": "invalid worker row"})
                continue
            if "error" in row:
                results.append({"error": str(row["error"])[:300]})
                continue
            try:
                cost = replay_cost(instance, row.get("actions"))
                results.append({"cost": cost})
            except ValueError as exc:
                results.append({"error": str(exc)})
        return results


class InvalidBatch(Exception):
    """An invalid or timed-out batch that can be retried per instance."""
