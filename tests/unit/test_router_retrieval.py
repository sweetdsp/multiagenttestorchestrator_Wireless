import json

import pytest
from pydantic import BaseModel

from src import config
from src.llm_router import DualModeLLMRouter, TierError
from src.retrieval import Retriever, classify_similarity, jaccard, signature
from src.schemas import FailureFacts


class Out(BaseModel):
    text: str


def offline():
    return Out(text="offline-answer")


@pytest.fixture
def live_env(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_MODEL", "m-openai")
    monkeypatch.setenv("GEMINI_API_KEY", "g-test")
    monkeypatch.setenv("GEMINI_MODEL", "m-gemini")
    return tmp_path


def ok(text):
    return lambda *a: (Out(text=text), 11, 7)


def boom(exc):
    def f(*a):
        raise exc
    return f


# ---------------------------------------------------------------- router
def test_offline_is_default_in_tests(tmp_path):
    r = DualModeLLMRouter(cache_dir=tmp_path)
    res = r.complete("rca", "p", Out, offline=offline)
    assert res.tier == "offline" and res.value.text == "offline-answer"


def test_offline_mode_forces_tier3_even_with_keys(live_env):
    r = DualModeLLMRouter("offline", openai_fn=ok("x"), cache_dir=live_env)
    assert r.complete("rca", "p", Out, offline=offline).tier == "offline"


def test_live_without_keys_falls_to_offline_with_reasons(tmp_path):
    r = DualModeLLMRouter("live", cache_dir=tmp_path)
    res = r.complete("rca", "p", Out, offline=offline)
    assert res.tier == "offline" and "OPENAI_API_KEY" in res.fallback_reason and "GEMINI_API_KEY" in res.fallback_reason


def test_missing_model_name_skips_tier(live_env, monkeypatch):
    monkeypatch.delenv("OPENAI_MODEL")
    r = DualModeLLMRouter("live", openai_fn=ok("never"), gemini_fn=ok("gem"), cache_dir=live_env)
    res = r.complete("rca", "p", Out, offline=offline)
    assert res.tier == "gemini" and "OPENAI_MODEL not set" in res.fallback_reason


def test_openai_primary(live_env):
    r = DualModeLLMRouter("live", openai_fn=ok("oa"), gemini_fn=ok("gem"), cache_dir=live_env)
    res = r.complete("rca", "p", Out, offline=offline)
    assert (res.tier, res.value.text, res.tokens_in, res.tokens_out) == ("openai", "oa", 11, 7)


@pytest.mark.parametrize("exc", [TimeoutError("15 s"), RuntimeError("500"), ValueError("schema invalid")])
def test_openai_failure_falls_to_gemini(live_env, exc):
    r = DualModeLLMRouter("live", openai_fn=boom(exc), gemini_fn=ok("gem"), cache_dir=live_env)
    res = r.complete("rca", "p", Out, offline=offline)
    assert res.tier == "gemini" and type(exc).__name__ in res.fallback_reason


def test_gemini_rate_limit_backs_off_then_succeeds(live_env):
    calls, sleeps = [], []

    def flaky(*a):
        calls.append(1)
        if len(calls) < 3:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        return Out(text="late"), 1, 1

    r = DualModeLLMRouter("live", openai_fn=boom(RuntimeError("down")), gemini_fn=flaky, cache_dir=live_env, sleep=sleeps.append)
    res = r.complete("rca", "p", Out, offline=offline)
    assert res.tier == "gemini" and len(calls) == 3 and sleeps == [config.GEMINI_BACKOFF_S, config.GEMINI_BACKOFF_S * 2]


def test_both_fail_falls_to_offline(live_env):
    r = DualModeLLMRouter("live", openai_fn=boom(RuntimeError("a")), gemini_fn=boom(TierError("b")), cache_dir=live_env, sleep=lambda s: None)
    res = r.complete("rca", "p", Out, offline=offline)
    assert res.tier == "offline" and "openai" in res.fallback_reason and "gemini" in res.fallback_reason


def test_cache_makes_replay_free(live_env):
    n = []
    r = DualModeLLMRouter("live", openai_fn=lambda *a: (n.append(1), (Out(text="oa"), 5, 5))[1], cache_dir=live_env)
    r.complete("rca", "same", Out, offline=offline)
    again = r.complete("rca", "same", Out, offline=offline)
    assert len(n) == 1 and again.cached and again.value.text == "oa"
    assert r.totals()["calls"] == 2


def test_max_tokens_passed_per_task(live_env):
    seen = {}

    def spy(system, prompt, schema, max_tokens, model, key):
        seen.update(max_tokens=max_tokens, model=model)
        return Out(text="x"), 1, 1

    DualModeLLMRouter("live", openai_fn=spy, cache_dir=live_env).complete("jira_draft", "p", Out, offline=offline)
    assert seen == {"max_tokens": 500, "model": "m-openai"}
    with pytest.raises(ValueError):
        DualModeLLMRouter("live", cache_dir=live_env).complete("nope", "p", Out, offline=offline)


def test_trace_and_totals(live_env):
    r = DualModeLLMRouter("live", openai_fn=ok("a"), cache_dir=live_env)
    r.complete("rca", "p1", Out, offline=offline)
    t = r.totals()
    assert t["calls"] == 1 and t["tokens_in"] == 11 and t["tiers"] == {"openai": 1}
    assert r.trace_dicts()[0]["model"] == "m-openai"


# ---------------------------------------------------------------- retrieval
def facts_of(pr, tmp_path):
    from src.agents.diff_risk import DiffRiskAgent
    from src.diff_parser import parse_unified_diff
    from src.tools.log_parsers import parse_failures
    from src.tools.sim_runner import WirelessSimRunner

    d = config.SAMPLE_PR_DIR / pr
    meta = json.loads((d / "meta.json").read_text())
    plan = DiffRiskAgent().run(parse_unified_diff(pr, (d / "change.diff").read_text()))
    res = WirelessSimRunner().run(plan, meta["fault"], tmp_path)
    return parse_failures(res.out_dir, res.results)[0].model_dump()


@pytest.mark.parametrize("pr,jira,cls", [("PR-101", "WCONN-418", "NEW_DEFECT"), ("PR-102", "WCONN-312", "DUPLICATE"),
                                         ("PR-103", "WCONN-355", "AMBIGUOUS")])
def test_named_pr_duplicate_classes(pr, jira, cls, tmp_path):
    r = Retriever()
    hits = r.search_jira(facts_of(pr, tmp_path))
    assert hits[0].ticket["jira_id"] == jira
    assert classify_similarity(hits[0].similarity) == cls, hits[0].similarity


def test_threshold_boundaries():
    assert classify_similarity(0.85) == "DUPLICATE" and classify_similarity(0.8499) == "AMBIGUOUS"
    assert classify_similarity(0.65) == "AMBIGUOUS" and classify_similarity(0.6499) == "NEW_DEFECT"
    assert classify_similarity(None) == "NEW_DEFECT"


def test_pr101_top_kb_chunks_include_error_and_supervision(tmp_path):
    r = Retriever()
    f = facts_of("PR-101", tmp_path)
    ids = [h.chunk["chunk_id"] for h in r.search_kb(r.kb_query(f), k=6)]
    assert "core_v1_partF_0x08" in ids and "core_v4_partE_7.8.12" in ids


def test_signature_and_jaccard():
    f = FailureFacts(test_id="t", subsystem="BLE_ACL_LINK", hci_status_code="0x08", conn_interval_ms=7.5, supervision_timeout_ms=100,
                     rssi_dbm=-84, pta_denials_per_s=19, raw_log_path="p")
    s = signature(f.model_dump())
    assert {"sub:BLE_ACL_LINK", "hci:0x08", "low_rssi", "short_lsto", "min_interval", "pta_high"} <= s
    assert jaccard(s, s) == 1.0 and jaccard(s, frozenset()) == 0.0
