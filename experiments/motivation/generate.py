"""Request one frozen completion per skill per round, then save its source and provenance."""
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import ssl
import time
from urllib import error, request

ROOT = Path(__file__).resolve().parent
HOST = "llm.cs.cityu.edu.hk"
MODEL = "CS/DeepSeek-V4-Flash-FP8"
CONFIRMATION_SEEDS = {"confirmation2": 202612082, "confirmation3": 202612083}
SYSTEM = "Implement the supplied design skill faithfully. Return Python source only."
TASK = """Write a single deterministic Python function
select_next_node(current, depot, unvisited, distances) -> int
for a constructive Euclidean traveling salesman solver. The route starts and ends
at depot 0. Return exactly one city ID from unvisited (a tuple of integers).
distances[i][j] is the distance between cities i and j. The evaluator runs the
function at every step. Implement the given design guidance. Resolve equally
ranked candidates by smaller ID. Use ordinary Python arithmetic and builtins;
no imports, I/O, global state, or random numbers. Be efficient for up to 200
cities. Supply code only.

Design skill:
"""

def credential(path):
    if not path:
        return os.environ["CITYU_API_KEY"]
    params = ast.parse("f(" + Path(path).read_text() + ")", mode="eval").body.keywords
    config = {item.arg: ast.literal_eval(item.value) for item in params}
    if config.get("host") != HOST:
        raise ValueError("Credential host differs from the fixed study endpoint.")
    return config["key"][0]

def save(path, content):
    temp = path.with_suffix(path.suffix + ".part")
    temp.write_text(content, encoding="utf-8")
    temp.replace(path)

def generate(folder, name, key_file):
    prompt = TASK + (ROOT / "skills" / (name + ".txt")).read_text()
    payload = {"model": MODEL, "messages": [{"role": "system", "content": SYSTEM},
               {"role": "user", "content": prompt}], "temperature": 0.7, "max_tokens": 4500}
    if folder.name in CONFIRMATION_SEEDS:
        payload["seed"] = CONFIRMATION_SEEDS[folder.name]
        payload["user"] = "motivation-tsp-" + folder.name
    raw = json.dumps(payload).encode()
    digest = hashlib.sha256(raw).hexdigest()
    log = folder / (name + ".json")
    if log.exists():
        record = json.loads(log.read_text())
        if record["request_sha256"] != digest:
            raise ValueError("A cached completion belongs to a different prompt.")
    else:
        key = credential(key_file)
        tls = ssl.create_default_context(cafile="/etc/ssl/cert.pem")
        tls.maximum_version = ssl.TLSVersion.TLSv1_2
        query = request.Request("https://" + HOST + "/v1/chat/completions", data=raw,
                headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
        for attempt in range(3):
            try:
                with request.urlopen(query, timeout=150, context=tls) as response:
                    answer = json.load(response)
                break
            except error.HTTPError as exc:
                if exc.code not in (408, 425, 429, 500, 502, 503, 504) or attempt == 2:
                    raise RuntimeError(f"CityU HTTP {exc.code}") from None
            except (OSError, error.URLError) as exc:
                if attempt == 2:
                    raise RuntimeError("CityU transport failed: " + type(exc).__name__) from None
            time.sleep(2 ** (attempt + 1))
        choice = answer["choices"][0]
        content = choice["message"].get("content") or ""
        if key in content:
            raise RuntimeError("Unexpected credential material in returned text.")
        record = {"timestamp": datetime.now(timezone.utc).isoformat(), "request_sha256": digest,
                  "request": payload, "model_returned": answer.get("model"),
                  "completion_id": answer.get("id"), "usage": answer.get("usage"),
                  "finish_reason": choice.get("finish_reason"), "content": content}
        save(log, json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    lines = record["content"].strip().splitlines()
    if len(lines) >= 2 and lines[0].startswith("```") and lines[-1].strip() == "```":
        lines = lines[1:-1]
    save(folder / (name + ".py"), "\n".join(lines) + "\n")
    print(f"{folder.name}/{name}: {record['finish_reason']}", flush=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("round", choices=["round1", "round2", "round3", *CONFIRMATION_SEEDS])
    parser.add_argument("--key-file", help="Alternatively set CITYU_API_KEY.")
    options = parser.parse_args()
    folder = ROOT / "runs" / options.round
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("ABC" if options.round == "round1" else "AB"):
        generate(folder, name, options.key_file)
