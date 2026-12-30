import hashlib
import json
import os
import threading
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

PRICES = {"claude-haiku-5-5": (0.10, 0.50)}  # USD per 1M tokens (input, output)


class BudgetExceeded(Exception):
    pass


class ModelUnavailable(Exception):
    pass


@dataclass
class Reply:
    text: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    cached: bool = False


def _write_atomic(p: Path, text: str) -> None:
    """Other threads see the old file or the new one, never a partial one."""
    tmp = p.with_name(f"{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text)
    os.replace(tmp, p)


def cache_key(request: dict) -> str:
    return hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()


class Cache:
    def __init__(self, dir: Path):
        self.dir = Path(dir)

    def _path(self, key: str) -> Path:
        return self.dir / key[:2] / f"{key}.json"

    def get(self, key: str) -> dict | None:
        p = self._path(key)
        return json.loads(p.read_text()) if p.exists() else None

    def put(self, key: str, value: dict) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        _write_atomic(p, json.dumps(value))


class CostTracker:
    # shortcut: reservations live in memory (one process per run), spend lives in the file.
    def __init__(self, path: Path, warn_at: float = 40.0, stop_at: float = 50.0):
        self.path, self.warn_at, self.stop_at = Path(path), warn_at, stop_at
        self._reserved: dict[str, float] = {}
        self._lock = threading.Lock()

    def _entries(self) -> list[dict]:
        return json.loads(self.path.read_text()) if self.path.exists() else []

    def spent(self) -> float:
        return sum(e["usd"] for e in self._entries())

    def charge(self, usd: float, run_id: str) -> None:
        with self._lock:
            entries = self._entries()
            before = sum(e["usd"] for e in entries)
            mine = next((e for e in entries if e["run_id"] == run_id), None)
            if mine is None:  # one entry per run, so the file stays small over thousands of calls
                entries.append(mine := {"run_id": run_id, "usd": 0.0})
            mine.update(usd=mine["usd"] + usd, t=time.time())
            self.path.parent.mkdir(parents=True, exist_ok=True)
            _write_atomic(self.path, json.dumps(entries, indent=1))
        if before < self.warn_at <= before + usd:
            print(f"WARNING: API spend ${before + usd:.2f} crossed ${self.warn_at:.2f} (hard stop ${self.stop_at:.2f})")

    def reserve(self, usd: float, run_id: str) -> None:
        self._reserved[run_id] = usd

    def release(self, run_id: str) -> None:
        self._reserved.pop(run_id, None)

    def check(self, est_usd: float, *, reservation_id: str | None = None) -> None:
        """Raise before a call that would pass the hard stop. With reservation_id (a final run), that run's own
        reservation is excluded from the held total, and its own spend so far must not exceed it."""
        held = sum(v for k, v in self._reserved.items() if k != reservation_id)
        total = self.spent() + held + est_usd
        if total > self.stop_at:
            raise BudgetExceeded(f"${total:.2f} would exceed the ${self.stop_at:.2f} hard stop")
        if reservation_id in self._reserved:
            own = sum(e["usd"] for e in self._entries() if e["run_id"] == reservation_id)
            if own > self._reserved[reservation_id]:
                raise BudgetExceeded(f"run spend ${own:.4f} exceeds its ${self._reserved[reservation_id]:.4f} reservation")


def _err_text(resp) -> str:
    try:
        return str(resp.json().get("error", ""))
    except (ValueError, AttributeError):
        return ""


class OllamaChat:
    def __init__(self, model: str, *, base_url: str = "http://localhost:11434", cache: Cache,
                 client: httpx.Client | None = None, sleep=time.sleep, options: dict | None = None):
        self.model, self.base_url, self.cache, self.sleep = model, base_url, cache, sleep
        self.options = options or {}  # e.g. num_ctx: Ollama cuts a longer prompt without an error
        self.http = client or httpx.Client(timeout=300)

    def chat(self, messages: list[dict], *, seed: int, temperature: float = 0.7) -> Reply:
        body = {"model": self.model, "messages": messages, "stream": False, "format": "json", "think": False,
                "options": {"temperature": temperature, "seed": seed, **self.options}}
        key = cache_key(body)
        if hit := self.cache.get(key):
            return Reply(**hit, cached=True)
        for delay in (2, 8, 30, None):  # transient 5xx / timeouts: retry with backoff, then give up
            try:
                resp = self.http.post(f"{self.base_url}/api/chat", json=body)
            except httpx.TransportError as e:  # Ollama restarting or a dropped connection; default_chat checked it was up
                err = repr(e)
            else:
                if resp.status_code < 500:
                    break
                if "token repeat limit" in _err_text(resp):  # deterministic model degeneration, not unavailability
                    reply = Reply("", 0, 0, 0.0)
                    self.cache.put(key, {k: v for k, v in asdict(reply).items() if k != "cached"})
                    return reply
                err = f"HTTP {resp.status_code}"
            if delay is None:
                raise ModelUnavailable(f"Ollama failed after 3 retries: {err}")
            self.sleep(delay)
        resp.raise_for_status()
        d = resp.json()
        reply = Reply(d["message"]["content"], d.get("prompt_eval_count", 0), d.get("eval_count", 0), 0.0)
        self.cache.put(key, {k: v for k, v in asdict(reply).items() if k != "cached"})
        return reply


class ClaudeChat:
    def __init__(self, model: str, *, cache: Cache, tracker: CostTracker, run_id: str, final: bool = False,
                 client=None):
        PRICES[model]  # unknown model -> KeyError before any spend
        self.model, self.cache, self.tracker, self.run_id, self.final = model, cache, tracker, run_id, final
        if client is None:
            import anthropic
            client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        self.client = client
        self._last_cost = 0.01

    def chat(self, messages: list[dict], *, seed: int, temperature=None) -> Reply:
        system = messages[0]["content"] if messages and messages[0]["role"] == "system" else None
        rest = messages[1:] if system is not None else messages
        key = cache_key({"model": self.model, "system": system, "messages": rest, "seed": seed})
        if hit := self.cache.get(key):
            return Reply(**hit, cached=True)
        self.tracker.check(self._last_cost, reservation_id=self.run_id if self.final else None)
        kw = {"system": system} if system is not None else {}
        resp = self.client.messages.create(model=self.model, max_tokens=1024, messages=rest,
                                           output_config={"effort": "low"}, thinking={"type": "disabled"}, **kw)
        p_in, p_out = PRICES[self.model]
        u = resp.usage
        text = "".join(b.text for b in resp.content if b.type == "text")
        reply = Reply(text, u.input_tokens, u.output_tokens, (u.input_tokens * p_in + u.output_tokens * p_out) / 1e6)
        self.tracker.charge(reply.cost_usd, self.run_id)
        self._last_cost = reply.cost_usd
        self.cache.put(key, {k: v for k, v in asdict(reply).items() if k != "cached"})
        return reply


class OpenRouterChat:
    """Thread-safe. `request` is the config's extra request body; it must lock one provider endpoint, because
    OpenRouter otherwise moves between providers that serve the same model at different precisions. A null in it
    means "do not send this" (Claude takes no seed or temperature); the seed still separates the cached samples."""
    URL = "https://openrouter.ai/api/v1/chat/completions"
    DELAYS = (2, 8, 30, 60, 120, 300, 300)  # a provider's rate limit can last minutes, and a final run happens once

    def __init__(self, model: str, *, request: dict, cache: Cache, tracker: CostTracker, run_id: str,
                 final: bool = False, client: httpx.Client | None = None, sleep=time.sleep):
        prov = request.get("provider", {})
        if len(prov.get("only", [])) != 1 or prov.get("allow_fallbacks") is not False:
            raise ValueError("request.provider needs exactly one 'only' endpoint and allow_fallbacks false")
        if client is None:
            if not (key := os.environ.get("OPENROUTER_API_KEY")):
                raise ModelUnavailable("OPENROUTER_API_KEY is not set")
            client = httpx.Client(timeout=300, headers={"Authorization": f"Bearer {key}"})
        self.model, self.request, self.cache, self.tracker = model, request, cache, tracker
        self.run_id, self.final, self.http, self.sleep = run_id, final, client, sleep
        self.providers: Counter = Counter()  # who really served the paid calls, for the run's summary
        self._last_cost = 0.01
        self._locks: dict[str, threading.Lock] = {}

    def chat(self, messages: list[dict], *, seed: int, temperature: float = 0.7) -> Reply:
        body = {"max_tokens": 1024, "response_format": {"type": "json_object"}, **self.request,
                "model": self.model, "messages": messages, "seed": seed, "temperature": temperature}
        key = cache_key(body)
        # Episodes share prefixes: the second thread to need a reply waits for it instead of buying another one.
        with self._locks.setdefault(key, threading.Lock()):
            if hit := self.cache.get(key):
                return Reply(**hit, cached=True)
            # shortcut: calls in flight are not held against the cap, so it can be passed by one call per worker
            self.tracker.check(self._last_cost, reservation_id=self.run_id if self.final else None)
            d = self._post({k: v for k, v in body.items() if self.request.get(k, v) is not None})
            u = d["usage"]
            reply = Reply(d["choices"][0]["message"].get("content") or "", u["prompt_tokens"], u["completion_tokens"],
                          u["cost"])
            self.tracker.charge(reply.cost_usd, self.run_id)
            self._last_cost = reply.cost_usd
            self.cache.put(key, {k: v for k, v in asdict(reply).items() if k != "cached"})
            self.providers[str(d.get("provider"))] += 1
            return reply

    def _post(self, body: dict) -> dict:
        for delay in (*self.DELAYS, None):
            wait = 0.0
            try:
                resp = self.http.post(self.URL, json=body)
                d = resp.json()
            except (httpx.TransportError, ValueError) as e:
                err = repr(e)
            else:
                choice = (d.get("choices") or [{}])[0]
                error = d.get("error") or choice.get("error")
                if resp.status_code == 200 and not error and "message" in choice:
                    return d
                code = (error or {}).get("code", resp.status_code)  # an upstream failure can arrive inside a 200
                err = f"HTTP {resp.status_code}, code {code}: {(error or {}).get('message', 'no reply')}"
                if code in (400, 401, 402, 403, 404):  # bad request, key, credit or model: retrying cannot help
                    raise ModelUnavailable(f"OpenRouter refused: {err}")
                try:
                    wait = min(float(resp.headers.get("Retry-After", 0)), 300.0)
                except ValueError:
                    pass
            if delay is None:
                raise ModelUnavailable(f"OpenRouter failed after {len(self.DELAYS)} retries: {err}")
            self.sleep(max(delay, wait))
