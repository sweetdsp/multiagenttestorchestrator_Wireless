# Detailed design: agents, orchestrator and code

This is the code-level companion to [DESIGN.md](DESIGN.md) (the design of record, with rationale and the implementation log) and [ARCHITECTURE.md](ARCHITECTURE.md) (Mermaid flows). Every snippet below is copied from `src/` and abridged only where marked `# ...`. Numbers are measured with `LLM_MODE=offline`.

![System architecture: every agent, the orchestrator and the data flow](diagrams/system-architecture.png)

Diagram source: [`diagrams/system-architecture.svg`](diagrams/system-architecture.svg) (hand-editable SVG; the PNG is a render of it).

## 1. What the system does

A pull request changes wireless firmware. The platform decides which of 1,200 tests to run, runs them on a simulated testbed with the PR's fault injected, turns the raw logs into facts, explains and classifies the failure with spec citations, drafts a Jira ticket, and has a verifier check every claim in that draft before anyone can file it.

| Stage | Component | Kind | Input contract | Output contract |
| --- | --- | --- | --- | --- |
| 0 | `diff_parser` | deterministic | PR folder | `PRDiffPayload` (I1) |
| 1 | `DiffRiskAgent` | agent | I1 | `SelectedTestPlan` (I2) |
| 2 | `WirelessSimRunner` | tool | I2 + fault | log files, `results.json` |
| 3 | `LogParsers` | tool | log files | `FailureFacts` (I3, frozen) |
| 4 | `LogTriageRCAAgent` | agent (RAG) | I3 | `RCATriageAssessment` (I4) |
| 5 | `JiraCopilotAgent` | agent | I3 + I4 | `DraftJiraTicket` (I5) |
| 6 | `GuardrailVerifierAgent` | agent, no LLM | I5 + I3 + I4 + KB | `VerifiedTriageResult` (I6) |

Principles that shape every module:

1. **Facts are parsed, not generated.** I3 comes from regex and state machines and is a frozen model.
2. **The LLM is optional and boxed in.** Offline mode (default, used by all tests) runs the same pipeline with rule templates. In Live mode an LLM can only change prose or a bounded score nudge.
3. **Every claim is checkable.** Claims are built by code and re-traced by an independent verifier.
4. **Numbers live in `src/config.py`.** No inline thresholds.
5. **Nothing reaches Jira without the verifier and an explicit click.**

## 2. Repository map

```
src/
  schemas.py          contracts I1-I6
  config.py           weights, thresholds, paths, env settings
  orchestrator.py     PipelineOrchestrator, StageRecord, PipelineRun
  diff_parser.py      unified diff -> PRDiffPayload
  data_access.py      loaders for catalog, dependency map, history, KB
  retrieval.py        BM25, signatures, hybrid similarity
  llm_router.py       DualModeLLMRouter (OpenAI -> Gemini -> Offline)
  evaluation.py       60-case golden gates
  agents/             diff_risk, triage_rca, jira_copilot, verifier
  tools/              sim_runner, log_parsers
  integrations/       jira_adapter (Mock and Cloud)
app/                  Streamlit: Home + 4 pages
web/                  static dashboard for Vercel (data.json snapshot)
scripts/              seeded data generators, build_static, eval_live
data/, sample_prs/    generated, committed, drift-checked
tests/unit, tests/eval
```

## 3. Typed contracts (`src/schemas.py`)

All models are Pydantic v2 with `extra="forbid"`. The six class names are fixed by project rule.

I1 refuses empty or inconsistent input before any agent runs:

```python
class PRDiffPayload(_Model):
    pr_id: str = Field(min_length=1)
    changed_files: list[str] = Field(min_length=1)
    diff_hunks: list[DiffHunk] = Field(min_length=1)
    author_notes: str = ""

    @model_validator(mode="after")
    def _hunks_belong_to_changed_files(self) -> PRDiffPayload:
        known = set(self.changed_files)
        stray = [h.file for h in self.diff_hunks if h.file not in known]
        if stray:
            raise ValueError(f"diff hunk(s) reference files not in changed_files: {sorted(set(stray))}")
        if not any(h.added or h.removed for h in self.diff_hunks):
            raise ValueError("diff contains no added or removed lines")
        return self
```

I3 is frozen, so nothing downstream can alter a parsed value:

```python
class FailureFacts(_Model):
    model_config = ConfigDict(extra="forbid", frozen=True)

    test_id: str
    subsystem: str
    hci_status_code: str | None = None
    hci_status_name: str | None = None
    conn_interval_ms: float | None = None
    peripheral_latency: int | None = None
    supervision_timeout_ms: float | None = None
    rssi_dbm: int | None = None
    pta_denials_per_s: int | None = None
    assert_location: str | None = None
    raw_log_path: str
    log_line_refs: tuple[int, ...] = ()
    # ... crash_task, crash_pc, heap_watermark_bytes, retransmissions, throughput_kbps, symptom
```

I5 carries checkable `Claim` objects, and I6 makes the gate structurally consistent (a ready result must have an approved ticket and no violations):

```python
ClaimKind = Literal["hci_status", "metric", "assert_location", "spec_quote", "duplicate_ref"]

class Claim(_Model):
    kind: ClaimKind
    value: str               # the code / number / quote / jira id being asserted
    field: str | None = None # I3 field name for kind="metric"
    chunk_id: str | None = None  # KB chunk for kind="spec_quote"
    text: str = ""

class VerifiedTriageResult(_Model):
    gate_status: GateStatus
    citation_check_passed: bool
    violation_reasons: list[str] = Field(default_factory=list)
    approved_ticket: DraftJiraTicket | None = None
    audit_trail: list[AuditEntry] = Field(default_factory=list)
    # ... classification, confidence, spec_citations, ungrounded_claims, draft

    @model_validator(mode="after")
    def _ready_means_approved(self) -> VerifiedTriageResult:
        if self.gate_status == GateStatus.READY_FOR_FILING:
            if self.approved_ticket is None:
                raise ValueError("READY_FOR_FILING requires approved_ticket")
            if self.violation_reasons:
                raise ValueError("READY_FOR_FILING cannot carry violation_reasons")
        elif self.approved_ticket is not None:
            raise ValueError("NEEDS_ENGINEER_TRIAGE must not carry approved_ticket")
        return self
```

## 4. Configuration (`src/config.py`)

```python
RISK_WEIGHTS = {"D": 0.45, "H": 0.25, "E": 0.15, "C": 0.15}
DEPENDENCY_SCORES = {"function": 1.0, "file": 0.6, "subsystem": 0.3, "none": 0.0}
TIER_CRITICAL_MIN = 0.65   # R >= this: run on the PR
TIER_MEDIUM_MIN = 0.35     # R >= this (and below critical): defer to nightly gate
COMPLIANCE_FLOOR = 0.65
LLM_ADJUSTMENT_MAX = 0.10

DUPLICATE_MIN_SIMILARITY = 0.85
AMBIGUOUS_MIN_SIMILARITY = 0.65
SIMILARITY_WEIGHTS = {"signature": 0.5, "text": 0.5}
CONFIDENCE_WEIGHTS = {"retrieval": 0.4, "grounding": 0.4, "rule_agreement": 0.2}
CONFIDENCE_GATE = 0.80
BM25_NORMALISATION_SCALE = 14.0
MAX_TOKENS = {"risk_review": 300, "rca": 600, "jira_draft": 500}

def llm_mode() -> str:
    return os.environ.get("LLM_MODE", "offline").strip().lower()
```

Determinism: `SEED = 20261214` and `REFERENCE_DATE = date(2026, 12, 1)` fix every generator and every recency calculation. Keys and Jira settings are read only from environment variables.

## 5. PipelineOrchestrator (`src/orchestrator.py`)

A fixed state machine, not a swarm: `VALIDATE -> DIFF_RISK -> SIMULATE -> PARSE -> TRIAGE -> DRAFT -> VERIFY -> DONE`. Agents are built once in the constructor; in offline mode they get `router=None` and use their rule templates.

```python
class PipelineOrchestrator:
    def __init__(self, data_dir=None, router=None, runs_dir=None):
        self.router = router or DualModeLLMRouter()
        retriever = Retriever(data_dir)
        live = self.router if self.router.mode != "offline" else None
        self.diff_risk = DiffRiskAgent(data_dir, router=live)
        self.sim = WirelessSimRunner(data_dir)
        self.triage = LogTriageRCAAgent(data_dir, router=live, retriever=retriever)
        self.copilot = JiraCopilotAgent(router=live)
        self.verifier = GuardrailVerifierAgent(data_dir, retriever=retriever)
```

Every step goes through `_stage`, which times it, catches exceptions, and records the router tier and token use:

```python
def _stage(self, run, name, contract, trace_mark, fn, describe):
    t0 = time.perf_counter()
    try:
        out = fn()
    except Exception as e:
        run.stages.append(StageRecord(name, contract, "failed", (time.perf_counter() - t0) * 1000,
                                      detail=f"{type(e).__name__}: {str(e)[:200]}"))
        return None
    new = self.router.trace[trace_mark:]
    tier = ("+".join(sorted({t.tier for t in new}))) if new else "deterministic"
    run.stages.append(StageRecord(name, contract, "ok", ..., tier,
                                  sum(t.tokens_in for t in new), sum(t.tokens_out for t in new), describe(out)))
    return out
```

The per-failure loop shows the fallback policy: a failed triage stage becomes an AMBIGUOUS, confidence-0 assessment, so the verifier still runs and blocks filing.

```python
for facts in facts_list:
    assessment = self._stage(run, "LogTriageRCAAgent", "I4", mark, lambda f=facts: self.triage.run(f), ...)
    if assessment is None:  # fallback policy: failure => AMBIGUOUS, confidence 0
        assessment = RCATriageAssessment(
            classification=Classification.AMBIGUOUS, root_cause_hypothesis="Triage stage failed.", confidence=0.0,
            confidence_breakdown=ConfidenceBreakdown(retrieval=0.0, grounding=0.0, rule_agreement=0.0))
    draft = self._stage(run, "JiraCopilotAgent", "I5", mark, lambda f=facts, a=assessment: self.copilot.run(f, a), ...)
    verified = self._stage(run, "GuardrailVerifierAgent", "I6", len(self.router.trace),
                           lambda f=facts, a=assessment, d=draft: self.verifier.verify(d, f, a), ...)
    run.outcomes.append(FailureOutcome(facts, assessment, draft, verified))
```

| Situation | Behaviour |
| --- | --- |
| Empty or unparsable diff | halts at I1 with a validation message |
| DiffRiskAgent or simulator fails | run halted, reason recorded |
| Fault-catching test not selected | "No failures observed: the injected fault was not caught by the selected tests." |
| Triage fails | AMBIGUOUS, confidence 0, verifier blocks |
| Copilot or verifier fails | draft withheld |

The result is a `PipelineRun` holding the payload, plan, simulator result, one `FailureOutcome` (facts, assessment, draft, verified) per failing test, the `StageRecord` list, router trace and totals.

## 6. Agents and tools

### 6.1 DiffRiskAgent (`src/agents/diff_risk.py`)

Scores every catalog test with `R = 0.45 D + 0.25 H + 0.15 E + 0.15 C` (dependency, 30-run failure rate, recency, subsystem criticality). The scoring core is a pure function so the data generators calibrate against exactly this code.

```python
for t in catalog:
    if t.test_id in fn_tests:        d, why = ds["function"], "covers a changed function"
    elif t.test_id in file_tests:    d, why = ds["file"], "covers a changed file"
    elif t.subsystem in subsystems:  d, why = ds["subsystem"], "same subsystem as the change"
    else:                            d, why = ds["none"], "no dependency on the change"
    days = failure_days.get(t.test_id)
    h, e, c = history_rate(days), recency_boost(days), criticality(t.subsystem)
    raw = w["D"] * d + w["H"] * h + w["E"] * e + w["C"] * c
    floored = t.floor_applies and raw < config.COMPLIANCE_FLOOR
    out[t.test_id] = ScoreParts(d, why, h, e, c, raw, max(raw, config.COMPLIANCE_FLOOR) if t.floor_applies else raw, floored)
```

Tiering: `R >= 0.65` critical (selected, runs on the PR), `R >= 0.35` medium (deferred to the nightly gate), otherwise skipped. Mandatory OEM compliance and escaped-defect tests are floored at 0.65 so they are never skipped.

Live mode only: the LLM sees a compact summary and up to 20 borderline tests and may move `R` by at most `LLM_ADJUSTMENT_MAX`. The clamp and the floor are applied in code, and any failure leaves scores untouched.

```python
for tid, delta in adjustments.items():
    p = parts[tid]
    new = min(1.0, max(0.0, p.r + delta))
    if self.by_id[tid].floor_applies:   # the floor is a floor: LLM can never push a mandatory test below it
        new = max(new, config.COMPLIANCE_FLOOR)
    scores[tid] = new
```

Every selected test carries a plain-English rationale, in the form `D=1.0 (covers a changed function); H=...; E=...; C=...; R=...`. Demo results: PR-101 selects 168 of 1,200 (85.3% box time saved), PR-102 214, PR-103 142 (87.9%).

### 6.2 WirelessSimRunner (`src/tools/sim_runner.py`)

A deterministic tool: no LLM, no network, seeds derived from test ids. Passing tests get a short clean log. The PR's fault (from `meta.json`) is injected into the single test that catches it, in one of three documented formats.

```python
for tid in plan.selected_test_ids:
    t = self.by_id[tid]
    d = out / tid
    d.mkdir(exist_ok=True)
    if fault and tid == fault_test:
        self._write_fault(d, t, fault)
        res.results[tid] = "fail"
        res.failing_tests.append(tid)
        res.fault_injected = True
    else:
        self._write_pass(d, t)
        res.results[tid] = "pass"
```

| Fault kind | Log written |
| --- | --- |
| `hci_timeout`, `conn_failed`, `smp_mic` | `hci.log` (`hci-text/1`), plus `pta.log` when PTA denials are specified |
| `pta_glitch` | `pta.log` (`coex-pta/1`) |
| `gatt_assert` | `crash.log` (`fw-crash/1`) |

Example HCI line: `[000412] 12.452 > HCI_EVT  LE_Connection_Complete status=0x00 handle=0x0040 interval=6 latency=0 supervision_timeout=10`. The grammar is in `data/log_formats.md`.

### 6.3 LogParsers (`src/tools/log_parsers.py`)

Regex plus small state machines. The HCI parser walks the event sequence (connection command parameters, connection complete, RSSI, disconnection reason) and converts units: interval is units x 1.25 ms, supervision timeout is units x 10 ms. Disconnect reasons `0x00` and `0x16` are benign.

```python
if kind == "HCI_CMD" and name == "LE_Create_Connection":
    f["conn_interval_ms"] = int(kv["interval_max"]) * 1.25
    f["peripheral_latency"] = int(kv["latency"])
    f["supervision_timeout_ms"] = float(int(kv["supervision_timeout"]) * 10)
elif kind == "HCI_EVT" and name == "Disconnection_Complete":
    reason = kv["reason"].upper().replace("0X", "0x")
    if reason not in config.BENIGN_DISCONNECT_REASONS:
        f.update(failed=True, hci_status_code=reason)
        f["refs"].append(lineno)
```

The PTA parser counts denials per second (peak at or above 10 marks a failure), retransmissions, minimum throughput and A2DP glitches. The crash parser extracts assert `file:line`, task, PC, heap watermark, null dereference and large ATT writes. `parse_run` merges the logs of one test into one `FailureFacts`, with the primary signal ordered crash, then HCI, then PTA. Line numbers ride along in `log_line_refs` and end up in the Jira evidence block.

### 6.4 LogTriageRCAAgent (`src/agents/triage_rca.py`)

Retrieval-augmented triage. Steps: retrieve spec clauses (BM25, top 8) and add the exact HCI error-code clause as an anchor; retrieve similar past tickets; classify by threshold; write a cited RCA; compute confidence.

Classification is rule-based, always:

```python
top = dups[0].similarity if dups else None
rule_class = Classification(classify_similarity(top))   # >=0.85 DUPLICATE, [0.65,0.85) AMBIGUOUS, else NEW_DEFECT
```

In offline mode the RCA is assembled from template clauses. A clause that needs a spec chunk is emitted only if retrieval found that chunk, so the text can never cite what was not retrieved. Each citation is the best-matching sentence of the chunk, returned verbatim:

```python
def best_sentence(text, query_tokens):
    sents = _SENT_SPLIT.split(text)
    return max(sents, key=lambda s: (len(set(tokenize(s.replace("_", " "))) & query_tokens), -len(s)))
```

In Live mode the LLM may rewrite the hypothesis and give an opinion on the class. The opinion can only lower one term of the confidence:

```python
retrieval = max((by_id[c].normalized for c in cited_ids), default=0.0)
grounding = self._citation_grounding(citations)
agreement = 1.0 if agent_class == rule_class else config.RULE_DISAGREEMENT_SCORE
conf, bd = compute_confidence(retrieval, grounding, agreement)   # 0.4 retrieval + 0.4 grounding + 0.2 rule_agreement
```

If retrieval throws or returns nothing, the agent returns AMBIGUOUS with confidence 0.

### 6.5 JiraCopilotAgent (`src/agents/jira_copilot.py`)

Turns I3 and I4 into a `DraftJiraTicket`: summary, priority and severity, component, repro steps, an evidence block and the claims. Claims are built by code, so every claim of a real draft is traceable:

```python
def build_claims(f, a):
    claims = []
    if f.hci_status_code:
        claims.append(Claim(kind="hci_status", value=f.hci_status_code, text=f"HCI status {f.hci_status_code} ({f.hci_status_name})"))
    for field, unit in (("conn_interval_ms", "ms"), ("peripheral_latency", ""), ("supervision_timeout_ms", "ms"),
                        ("rssi_dbm", "dBm"), ("pta_denials_per_s", "denials/s"), ("retransmissions", ""), ("throughput_kbps", "kbps")):
        v = getattr(f, field)
        if v is not None:
            claims.append(Claim(kind="metric", field=field, value=_g(v), text=f"{field} = {_g(v)} {unit}".strip()))
    # ... assert_location, spec_quote per citation, duplicate_ref when DUPLICATE
    return claims
```

Priority rule: an assert or HCI `0x08`, `0x3E`, `0x3D` gives `P1-High` / `Major`, otherwise `P2-Medium` / `Minor`. The component comes from `config.SUBSYSTEM_TO_COMPONENT` (for example `FW-BLE-Controller`, `FW-Coex`). `linked_issue_id` is set when the class is DUPLICATE. In Live mode the LLM may rewrite only the summary and repro steps.

### 6.6 GuardrailVerifierAgent (`src/agents/verifier.py`)

No LLM. It traces each claim to I3 or a KB chunk:

```python
if c.kind == "metric":
    actual = getattr(f, c.field)
    ok = actual is not None and math.isclose(float(c.value), float(actual), abs_tol=1e-6)
    ...
if c.kind == "spec_quote":
    chunk = self.retriever.chunk_by_id(c.chunk_id or "")
    if chunk is None:
        return f"The draft cites spec clause {c.chunk_id}, which does not exist in the knowledge base."
    if _norm(c.value) not in _norm(chunk["text"]):
        return f"The quoted text for {c.chunk_id} does not appear verbatim in that clause."
```

It also scans the prose for hex codes and `WCONN-n` ids that appear in no allowed source, recomputes the confidence with `grounding = traced claims / all claims`, and applies the gate:

```python
ready = not reasons   # reasons collect: untraceable claim, altered quote, confidence < 0.80, AMBIGUOUS
return VerifiedTriageResult(
    gate_status=GateStatus.READY_FOR_FILING if ready else GateStatus.NEEDS_ENGINEER_TRIAGE,
    citation_check_passed=citation_ok, violation_reasons=reasons,
    approved_ticket=draft if ready else None, audit_trail=audit, ...)
```

The audit trail has one entry per check, for example `confidence >= 0.80: 0.96 = 0.4*retrieval 0.91 + 0.4*grounding 1.00 + 0.2*rule_agreement 1.00`.

## 7. Retrieval (`src/retrieval.py`)

- **Spec KB:** 26 chunks of Bluetooth Core Spec text, BM25 via `rank_bm25`. A raw score becomes a 0 to 1 retrieval value with `1 - exp(-score / 14)`.
- **Jira history:** 20 past tickets. BM25 gives a shortlist of 5, then a hybrid similarity.
- **Signature:** one function builds symptom tags (`sub:BLE_ACL_LINK`, `hci:0x08`, `pta_high`, `low_rssi`, `short_lsto`, ...) for both new failures and past tickets, so the two sides cannot drift apart.

```python
overlap = jaccard(sig_q, signature(t["profile"]))
cos = self._cos(qv, self._tfidf(self._ticket_docs[i]))
hits.append(JiraHit(t, round(w["signature"] * overlap + w["text"] * cos, 4), overlap, cos))

def classify_similarity(top):
    if top is None or top < config.AMBIGUOUS_MIN_SIMILARITY: return "NEW_DEFECT"
    if top >= config.DUPLICATE_MIN_SIMILARITY:               return "DUPLICATE"
    return "AMBIGUOUS"
```

## 8. DualModeLLMRouter (`src/llm_router.py`)

`router.complete(task, prompt, Schema, offline=fn)` always returns a validated Pydantic object plus the tier used. Tier 1 is OpenAI, tier 2 is Gemini with exponential back-off on rate limits, tier 3 is the offline function. A missing key or model, an error, a 15 second timeout or a schema-invalid answer drops to the next tier, so the demo never breaks.

```python
if self.mode == "offline":
    return self._offline(task, offline, "LLM_MODE=offline")
...
for attempt in range(config.GEMINI_MAX_RETRIES + 1):
    try:
        return self._live("gemini", self._gemini_fn, task, system, prompt, schema, max_tokens, gm, reasons)
    except Exception as e:
        if _is_rate_limit(e) and attempt < config.GEMINI_MAX_RETRIES:
            self._sleep(config.GEMINI_BACKOFF_S * (2**attempt)); continue
        reasons.append(f"gemini: {type(e).__name__}: {str(e)[:120]}"); break
return self._offline(task, offline, "; ".join(reasons))
```

Token discipline: a hard `max_tokens` per task from `config.MAX_TOKENS`, structured outputs, a stable system prompt first, a disk cache keyed by a hash of task, tier, model, prompt and schema, and per-call `TraceEntry` records (tier, tokens, latency, cost, fallback reason) that feed the Agent Trace page. Model names come only from `OPENAI_MODEL` and `GEMINI_MODEL`.

## 9. Jira integration (`src/integrations/jira_adapter.py`)

Both adapters call `_approved`, which refuses anything not `READY_FOR_FILING`. The live adapter also requires `confirmed=True`, which only the dashboard's File to Jira button passes.

```python
def _approved(v):
    if v.gate_status != GateStatus.READY_FOR_FILING or v.approved_ticket is None:
        raise NotApprovedError("Only READY_FOR_FILING tickets can be filed: " + ("; ".join(v.violation_reasons) or "no approved ticket"))
    return v.approved_ticket
```

`MockJiraAdapter` (default, used by tests) writes `runs/jira_outbox/*.json`. `JiraCloudAdapter` posts to `/rest/api/3/issue` with an Atlassian Document Format body, maps priority through `PRIORITY_TO_JIRA`, and for a duplicate adds a `Duplicate` issue link.

## 10. Interfaces and front ends

- **Streamlit app (`app/`):** `Home.py` plus Agent Trace, Suite Diff, Jira Review and KPI Scorecard. `app/common.py` runs the orchestrator once per PR and keeps the result in the browser session. `make demo` starts it.
- **Static dashboard (`web/`):** `scripts/build_static.py` runs every sample and eval PR offline and writes `web/data.json`; `web/index.html` renders it. `web/vercel.json` declares a static site, so deploy with Root Directory `web`. The static Jira button is a mock.
- **Commands:** `make data`, `make data-check`, `make test`, `make eval`, `make lint`, `make demo`, `make web`, `make web-check`, `make ci`.

## 11. Data and determinism

`scripts/` generates everything under `data/` and `sample_prs/` from fixed seeds: the 1,200-test catalog, dependency map, 30-day SQLite history, 26-chunk spec KB, 20-ticket Jira history, golden logs and the 60-case eval set. `make data-check` fails if regeneration would change a byte. Nothing is edited by hand.

## 12. Evaluation (`src/evaluation.py`)

60 labelled cases in Offline mode, five gates, enforced by `tests/eval/test_gates.py`:

| Gate | Target | Measured |
| --- | --- | --- |
| Test selection recall (20) | at least 19 | 19 / 20 (one designed miss: stale dependency map) |
| Cycle time saved (same 20) | median 75 to 90% | median 83.8% |
| Fact extraction (15 logs) | 15 / 15 | 15 / 15 |
| Duplicate triage (20) | at least 17, no DUPLICATE labelled NEW | 19 / 20, 0 violations |
| Citation grounding | 5 / 5 adversarial caught, 0 ungrounded in READY | 5 / 5, 0 ungrounded |

## 13. Worked examples (measured, offline)

**PR-101: supervision timeout lowered to 100 ms.** DiffRiskAgent selects 168 of 1,200 tests. The simulator injects `0x08` into `TC_BLE_CONN_0412`. The parser yields `hci_status_code=0x08`, interval 7.5 ms, supervision timeout 100 ms, RSSI -84 dBm, 19 PTA denials per second, line refs 412, 418, 431. Triage classifies NEW_DEFECT with confidence 0.96 (retrieval 0.91, grounding 1.00, rule agreement 1.00). The draft is `[BLE/ACL] 0x08 Connection Timeout: LSTO at 100 ms minimum under -84 dBm RSSI and PTA denial spike`, P1-High, `FW-BLE-Controller`, 11 claims, all traced. Gate: **READY_FOR_FILING**.

**PR-103: GATT MTU buffer refactor.** 142 of 1,200 selected. The crash log gives `assert_location=ble_gatt_server.c:287`, task `BLE_GATT_SRV`, symptoms `crash,null_deref,large_write`. The closest past ticket is WCONN-355 at similarity 0.72, which is AMBIGUOUS. Confidence is 0.92 and both claims trace, but the gate is **NEEDS_ENGINEER_TRIAGE** with the reason "Top duplicate WCONN-355 has similarity 0.72, inside the ambiguous band 0.65 to 0.85; an engineer must decide whether it is a duplicate." The File button stays disabled.

## 14. Extension points

- **New fault kind or log format:** add a renderer in `sim_runner.py`, a parser in `log_parsers.py`, fields in `FailureFacts`, and a generator in `scripts/`.
- **New claim kind:** extend `ClaimKind`, build it in `build_claims`, add a branch in `trace_claim`.
- **Different model:** set `OPENAI_MODEL` / `GEMINI_MODEL`; no code change.
- **Different thresholds:** change `src/config.py` only, then re-run `make eval`.
- **Real telemetry:** replace the simulator with a bench adapter that writes the same three log formats.
