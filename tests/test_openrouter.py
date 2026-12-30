import json
import threading
import time

import httpx
import pytest

from stfr import run
from stfr.llm import BudgetExceeded, Cache, CostTracker, ModelUnavailable, OllamaChat, OpenRouterChat
from tests.test_run import DONE, _root, cfg, final_cfg, go  # noqa: F401  (_root is an autouse fixture)

REQ = {"provider": {"only": ["deepinfra/fp8"], "allow_fallbacks": False}, "reasoning": {"enabled": False}}
MSGS = [{"role": "user", "content": "hi"}]


def ok(text=DONE, cost=0.001):
    return httpx.Response(200, json={"provider": "DeepInfra", "choices": [{"message": {"content": text}}],
                                     "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": cost}})


def make(tmp, handler, *, tracker=None, sleeps=None, **kw):
    return OpenRouterChat("qwen/qwen3-14b", request=REQ, cache=Cache(tmp / "cache"), run_id="r",
                          tracker=tracker or CostTracker(tmp / "cost.json"),
                          client=httpx.Client(transport=httpx.MockTransport(handler)),
                          sleep=(sleeps if sleeps is not None else []).append, **kw)


def test_request_locks_the_provider_and_reply_is_charged_and_cached(tmp_path):
    sent = []
    c = make(tmp_path, lambda r: sent.append(json.loads(r.content)) or ok())
    a, b = c.chat(MSGS, seed=7), c.chat(MSGS, seed=7)
    assert len(sent) == 1 and (a.cached, b.cached) == (False, True) and a.text == b.text == DONE
    assert sent[0]["provider"] == REQ["provider"] and sent[0]["reasoning"] == {"enabled": False}
    assert (sent[0]["seed"], sent[0]["model"], sent[0]["messages"]) == (7, "qwen/qwen3-14b", MSGS)
    assert c.tracker.spent() == pytest.approx(0.001) and c.providers == {"DeepInfra": 1}


def test_null_in_request_is_not_sent_but_each_seed_stays_its_own_sample(tmp_path):
    sent = []
    c = OpenRouterChat("anthropic/claude-haiku-5.5", request={**REQ, "seed": None, "temperature": None, "response_format": None},
                       cache=Cache(tmp_path / "cache"), run_id="r", tracker=CostTracker(tmp_path / "cost.json"),
                       client=httpx.Client(transport=httpx.MockTransport(lambda r: sent.append(json.loads(r.content)) or ok())))
    assert [c.chat(MSGS, seed=s).cached for s in (1, 2, 1)] == [False, False, True]
    assert len(sent) == 2 and not {"seed", "temperature", "response_format"} & sent[0].keys() and sent[0]["max_tokens"] == 1024


@pytest.mark.parametrize("prov", [{}, {"only": ["a", "b"], "allow_fallbacks": False}, {"only": ["a"]}])
def test_unlocked_provider_is_refused(tmp_path, prov):
    with pytest.raises(ValueError):
        OpenRouterChat("m", request={"provider": prov}, cache=Cache(tmp_path), tracker=None, run_id="r", client=object())


def test_missing_key_is_unavailable_and_key_is_only_in_the_header(tmp_path, monkeypatch):
    kw = dict(request=REQ, cache=Cache(tmp_path), tracker=None, run_id="r")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(ModelUnavailable):
        OpenRouterChat("m", **kw)
    monkeypatch.setenv("OPENROUTER_API_KEY", "k1")
    assert OpenRouterChat("m", **kw).http.headers["Authorization"] == "Bearer k1"


def test_retries_rate_limit_dropped_connection_and_error_inside_200(tmp_path):
    def drop(r):
        raise httpx.ReadError("gone", request=r)
    script = [lambda r: httpx.Response(429, headers={"Retry-After": "45"}, json={"error": {"code": 429, "message": "slow"}}),
              drop, lambda r: httpx.Response(200, json={"error": {"code": 502, "message": "upstream"}}), lambda r: ok()]
    sleeps = []
    assert make(tmp_path, lambda r: script.pop(0)(r), sleeps=sleeps).chat(MSGS, seed=0).text == DONE
    assert sleeps == [45, 8, 30]


def test_gives_up_after_retries_and_never_retries_a_refusal(tmp_path):
    calls = []
    def handler(code):
        return lambda r: calls.append(code) or httpx.Response(code, json={"error": {"code": code, "message": "no"}})
    for code, n in ((503, len(OpenRouterChat.DELAYS) + 1), (402, 1), (401, 1)):
        calls.clear()
        with pytest.raises(ModelUnavailable):
            make(tmp_path, handler(code)).chat(MSGS, seed=0)
        assert len(calls) == n
    assert not (tmp_path / "cost.json").exists()


def test_spend_cap_stops_before_the_call(tmp_path):
    t, calls = CostTracker(tmp_path / "cost.json", stop_at=0.0125), []
    c = make(tmp_path, lambda r: calls.append(1) or ok(cost=0.01), tracker=t)
    c.chat(MSGS, seed=0)
    with pytest.raises(BudgetExceeded):
        c.chat(MSGS, seed=1)
    assert len(calls) == 1


def test_threads_buy_one_reply_per_request_and_lose_no_charge(tmp_path):
    calls = []
    c = make(tmp_path, lambda r: time.sleep(0.01) or calls.append(1) or ok())
    ts = [threading.Thread(target=lambda s=s: c.chat(MSGS, seed=s)) for s in range(10) for _ in range(3)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert len(calls) == 10 and c.tracker.spent() == pytest.approx(0.01)


def test_parallel_and_sequential_runs_write_identical_logs(tmp_path, monkeypatch):
    def handler(r):
        b = json.loads(r.content)
        if any(m["role"] == "assistant" for m in b["messages"]):
            return ok()
        time.sleep(0.002 * (len(b["messages"][1]["content"]) % 5))  # finish out of order
        return ok(json.dumps({"tool": "update_field", "confidence": 1, "args": {
            "collection": "orders", "id": "o1", "field": "qty", "value": 9}}))
    logs = []
    for w in (1, 8):
        root = tmp_path / str(w)
        monkeypatch.setattr(run, "ROOT", root)
        p = cfg(root, provider="openrouter", model="qwen/qwen3-14b", request=REQ, workers=w, task_limit=6, seeds=[0, 1])
        fac = lambda c, *, cache, tracker, run_id, final: OpenRouterChat(  # noqa: E731
            c["model"], request=c["request"], cache=cache, tracker=tracker, run_id=run_id, final=final,
            client=httpx.Client(transport=httpx.MockTransport(handler)))
        assert go(root, "dev", p, factory=fac) == 0
        (d,) = (root / "results" / "runs").iterdir()
        summ = json.loads((d / "summary.json").read_text())
        assert summ["providers"]["DeepInfra"] > 0
        assert summ["cost_usd"] == pytest.approx(json.loads((root / "results" / "cost.json").read_text())[0]["usd"])
        logs.append((d / "episodes.jsonl").read_bytes())
    assert logs[0] == logs[1] and logs[0].count(b"\n") == 48


def test_workers_and_paid_final_are_guarded(tmp_path):
    assert go(tmp_path, "dev", cfg(tmp_path, workers=4)) == 2  # Ollama: one call at a time
    p = final_cfg(tmp_path, provider="openrouter", est_usd_per_episode=0.0)
    assert go(tmp_path, "final", p, git_status=lambda: "") == 2


def test_ollama_retries_dropped_connections_then_gives_up(tmp_path):
    good = lambda r: httpx.Response(200, json={"message": {"content": DONE}})
    def drop(err):
        def f(r):
            raise err("gone", request=r)
        return f
    def chat(script, sleeps):
        return OllamaChat("m", cache=Cache(tmp_path / str(len(script))), sleep=sleeps.append,
                          client=httpx.Client(transport=httpx.MockTransport(lambda r: script.pop(0)(r))))
    sleeps = []
    assert chat([drop(httpx.ReadError), drop(httpx.ConnectError), drop(httpx.WriteError), good], sleeps).chat(MSGS, seed=0).text == DONE
    assert sleeps == [2, 8, 30]
    with pytest.raises(ModelUnavailable):
        chat([drop(httpx.ConnectError)] * 5, []).chat(MSGS, seed=0)


def test_ollama_options_are_sent_and_leave_the_default_request_unchanged(tmp_path):
    sent = []
    h = lambda r: sent.append(json.loads(r.content)["options"]) or httpx.Response(200, json={"message": {"content": DONE}})
    for o in (None, {"num_ctx": 8192}):
        OllamaChat("m", cache=Cache(tmp_path), client=httpx.Client(transport=httpx.MockTransport(h)), options=o).chat(MSGS, seed=0)
    assert sent == [{"temperature": 0.7, "seed": 0}, {"temperature": 0.7, "seed": 0, "num_ctx": 8192}]
