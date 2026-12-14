"""DualModeLLMRouter: OpenAI -> Gemini -> Offline.

`complete(task, prompt, schema, offline=fn)` always returns a validated Pydantic object plus the tier used.
Any failure (missing key or model, error, 15 s timeout, rate limit, schema-invalid output) drops to the next tier,
so the demo never breaks. Token rules (design Section 9): hard max_tokens per task, structured outputs, stable
system prompt first (OpenAI prompt caching), responses cached on disk by input hash, per-run token/cost totals.
Model names come only from OPENAI_MODEL / GEMINI_MODEL; nothing is hard-coded.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from pydantic import BaseModel

from src import config

SYSTEM_PROMPT = (
    "You are a wireless (Bluetooth / Wi-Fi coexistence) QA engineer assistant. Use only the facts and retrieved "
    "text given. Never invent error codes, numbers or spec clauses. Reply with JSON matching the schema."
)

# call signature of a live tier: (system, prompt, schema, max_tokens, model, api_key) -> (parsed model, tokens_in, tokens_out)
LiveFn = Callable[[str, str, type[BaseModel], int, str, str], tuple[BaseModel, int, int]]


class TierError(Exception):
    pass


@dataclass
class TraceEntry:
    task: str
    tier: str
    model: str
    latency_ms: float
    tokens_in: int
    tokens_out: int
    cost_usd: float
    cached: bool
    fallback_reason: str | None


@dataclass
class RouterResult:
    value: BaseModel
    tier: str
    latency_ms: float
    tokens_in: int = 0
    tokens_out: int = 0
    fallback_reason: str | None = None
    cached: bool = False


# ----------------------------------------------------------------------------- real SDK wrappers
def _openai_call(system, prompt, schema, max_tokens, model, key):  # pragma: no cover - needs network
    from openai import OpenAI

    client = OpenAI(api_key=key, timeout=config.LLM_TIMEOUT_S, max_retries=0)
    resp = client.chat.completions.parse(
        model=model, messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        response_format=schema, max_completion_tokens=max_tokens,
    )
    parsed = resp.choices[0].message.parsed
    if parsed is None:
        raise TierError("openai returned no parsed output (refusal or truncation)")
    u = resp.usage
    return parsed, getattr(u, "prompt_tokens", 0), getattr(u, "completion_tokens", 0)


def _gemini_call(system, prompt, schema, max_tokens, model, key):  # pragma: no cover - needs network
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=config.LLM_TIMEOUT_S * 1000))
    resp = client.models.generate_content(
        model=model, contents=prompt,
        config=types.GenerateContentConfig(system_instruction=system, response_mime_type="application/json",
                                           response_schema=schema, max_output_tokens=max_tokens),
    )
    parsed = schema.model_validate_json(resp.text)
    um = resp.usage_metadata
    return parsed, getattr(um, "prompt_token_count", 0) or 0, getattr(um, "candidates_token_count", 0) or 0


def _is_rate_limit(exc: Exception) -> bool:
    s = f"{type(exc).__name__} {exc}".lower()
    return "429" in s or "resource_exhausted" in s or "rate" in s and "limit" in s


# ----------------------------------------------------------------------------- router
class DualModeLLMRouter:
    def __init__(self, mode: str | None = None, *, openai_fn: LiveFn | None = None, gemini_fn: LiveFn | None = None,
                 cache_dir: Path | None = None, sleep: Callable[[float], None] = time.sleep, use_cache: bool = True):
        self.mode = (mode or config.llm_mode()).lower()
        self._openai_fn = openai_fn or _openai_call
        self._gemini_fn = gemini_fn or _gemini_call
        self.cache_dir = Path(cache_dir) if cache_dir else config.RUNS_DIR / "llm_cache"
        self.use_cache = use_cache
        self._sleep = sleep
        self.trace: list[TraceEntry] = []

    # ------------------------------------------------------------------ public
    def complete(self, task: str, prompt: str, schema: type[BaseModel], *, offline: Callable[[], BaseModel],
                 system: str = SYSTEM_PROMPT) -> RouterResult:
        if task not in config.MAX_TOKENS:
            raise ValueError(f"unknown LLM task {task!r}; add it to config.MAX_TOKENS")
        max_tokens = config.MAX_TOKENS[task]
        reasons: list[str] = []
        if self.mode == "offline":
            return self._offline(task, offline, "LLM_MODE=offline")
        oa, gm = config.openai_settings(), config.gemini_settings()

        # tier 1: OpenAI
        if not oa["key"]:
            reasons.append("openai: OPENAI_API_KEY not set")
        elif not oa["model"]:
            reasons.append("openai: OPENAI_MODEL not set")
        else:
            hit = self._cache_get(task, "openai", oa["model"], system, prompt, schema)
            if hit:
                return self._record(task, hit, "openai", oa["model"], reasons, cached=True)
            try:
                return self._live("openai", self._openai_fn, task, system, prompt, schema, max_tokens, oa, reasons)
            except Exception as e:  # noqa: BLE001 - every failure means "fall to the next tier"
                reasons.append(f"openai: {type(e).__name__}: {str(e)[:120]}")

        # tier 2: Gemini free tier, with back-off on rate limits
        if not gm["key"]:
            reasons.append("gemini: GEMINI_API_KEY not set")
        elif not gm["model"]:
            reasons.append("gemini: GEMINI_MODEL not set")
        else:
            hit = self._cache_get(task, "gemini", gm["model"], system, prompt, schema)
            if hit:
                return self._record(task, hit, "gemini", gm["model"], reasons, cached=True)
            for attempt in range(config.GEMINI_MAX_RETRIES + 1):
                try:
                    return self._live("gemini", self._gemini_fn, task, system, prompt, schema, max_tokens, gm, reasons)
                except Exception as e:  # noqa: BLE001
                    if _is_rate_limit(e) and attempt < config.GEMINI_MAX_RETRIES:
                        self._sleep(config.GEMINI_BACKOFF_S * (2**attempt))
                        continue
                    reasons.append(f"gemini: {type(e).__name__}: {str(e)[:120]}")
                    break

        return self._offline(task, offline, "; ".join(reasons))

    def totals(self) -> dict:
        return {
            "calls": len(self.trace),
            "tokens_in": sum(t.tokens_in for t in self.trace),
            "tokens_out": sum(t.tokens_out for t in self.trace),
            "cost_usd": round(sum(t.cost_usd for t in self.trace), 6),
            "tiers": {tier: sum(1 for t in self.trace if t.tier == tier) for tier in sorted({t.tier for t in self.trace})},
        }

    def trace_dicts(self) -> list[dict]:
        return [asdict(t) for t in self.trace]

    # ------------------------------------------------------------------ internals
    def _live(self, tier, fn, task, system, prompt, schema, max_tokens, settings, reasons) -> RouterResult:
        t0 = time.perf_counter()
        value, tin, tout = fn(system, prompt, schema, max_tokens, settings["model"], settings["key"])
        value = schema.model_validate(value.model_dump())  # a schema-invalid answer raises -> next tier
        res = RouterResult(value, tier, (time.perf_counter() - t0) * 1000, tin, tout, "; ".join(reasons) or None)
        self._cache_put(task, tier, settings["model"], system, prompt, schema, res)
        self._trace(task, res, settings["model"])
        return res

    def _offline(self, task, offline, reason) -> RouterResult:
        t0 = time.perf_counter()
        value = offline()
        res = RouterResult(value, "offline", (time.perf_counter() - t0) * 1000, 0, 0, reason or None)
        self._trace(task, res, "rules+bm25")
        return res

    def _record(self, task, res: RouterResult, tier, model, reasons, cached) -> RouterResult:
        res.fallback_reason = "; ".join(reasons) or None
        res.cached = cached
        self._trace(task, res, model)
        return res

    def _trace(self, task, res: RouterResult, model: str) -> None:
        pin, pout = config.token_prices()
        cost = 0.0 if res.cached else res.tokens_in * pin / 1e6 + res.tokens_out * pout / 1e6
        self.trace.append(TraceEntry(task, res.tier, model, round(res.latency_ms, 2), res.tokens_in, res.tokens_out,
                                     cost, res.cached, res.fallback_reason))

    # -- disk cache (live tiers only; offline is already free)
    def _key(self, task, tier, model, system, prompt, schema) -> Path:
        h = hashlib.sha256(json.dumps([task, tier, model, system, prompt, schema.model_json_schema()], sort_keys=True).encode()).hexdigest()
        return self.cache_dir / f"{h}.json"

    def _cache_get(self, task, tier, model, system, prompt, schema) -> RouterResult | None:
        if not self.use_cache:
            return None
        p = self._key(task, tier, model, system, prompt, schema)
        if not p.exists():
            return None
        try:
            d = json.loads(p.read_text())
            return RouterResult(schema.model_validate(d["value"]), tier, 0.0, 0, 0, None, True)
        except Exception:  # noqa: BLE001 - corrupt cache entries are ignored
            return None

    def _cache_put(self, task, tier, model, system, prompt, schema, res: RouterResult) -> None:
        if not self.use_cache:
            return
        p = self._key(task, tier, model, system, prompt, schema)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"value": res.value.model_dump(mode="json"), "tier": tier, "model": model}))
