# Wireless QA Intelligence Platform — Design v3.1 (living document)

Dec 14, 2026 · @SATHISH PANDIAN DHANASEKARA PANDIAN

> **Living document.** v3 (as received) is preserved untouched in `docs/DESIGN_v3_original.md`. This file is updated in the same commit as the code it describes. Section 11 ("Implementation log") records every decision, deviation and measured number per build phase; sections 1–10 are corrected in place when the build proves them wrong.
>
> **Build status:** All 11 phases (0–10) complete. `make ci` (lint, unit tests, data-check, 60-case eval) is green; the only manual steps left are the open items in Section 12. See `PROGRESS.md` for the live checklist.

## What changed from v3 (v3.1, implementation)

| Area | v3 | v3.1 (as built) |
| --- | --- | --- |
| I3 FailureFacts | All numeric fields required | Numeric fields are `None` when the log format that produced the failure does not carry them (a crash dump has no connection interval). Frozen with tuple `log_line_refs`. Extra optional fields: crash task/pc, heap watermark, retransmissions, throughput, symptom tags |
| I1 PRDiffPayload | `diff_hunks[]` | `DiffHunk` objects: file, header, enclosing function, added and removed lines |
| I6 VerifiedTriageResult | Gate fields only | Also carries the audited I4 content (classification, confidence, citations, hypothesis, duplicates) as shown in the Section 3 example |
| PR-101/102/103 box-time saved | 86% / 82% / 88% (test-count based) | Selected counts are exactly 168 / 214 / 142; box-hour savings are computed from per-test durations: 85.3% / 81.8% / 87.9% |
| Spec KB | "exact clause text" | 23 of 26 chunks were checked against the public Core Spec HTML (5.4 / 6.2) and now hold copied clause sentences (`verified: true`, with `verified_against` and `fidelity`). 3 are not Core clauses or could not be fetched and stay `verified: false` (Section 12, O-1) |
| LLM model names | Phase 5 picks a default | No default is baked in. `OPENAI_MODEL` / `GEMINI_MODEL` must be set to enable a live tier; otherwise the router records the reason and falls through (Open item O-2) |

## What changed from v2

v3 fixes the naming and numeric inconsistencies in v2, corrects the PR-101 spec reasoning, and adds a session-by-session Claude Code build plan for a cloud GitHub workflow.

| Area | v2 | v3 |
| --- | --- | --- |
| Contract names | I4 and I6 had two names each | One canonical name per contract (Section 3) |
| Tool layer | "1 layer" vs "2 services" | 2 deterministic services: WirelessSimRunner, LogParsers |
| Live LLM | OpenAI or Gemini | OpenAI primary, Gemini free tier fallback, Offline last |
| Offline claim | "Runs identically in both modes" | Eval gates measured in Offline mode; Live mode must pass the same contracts and guardrails |
| Confidence | Undefined, effectively LLM self-report | Computed from retrieval, grounding and rule agreement |
| PR-101 RCA | Cited a formula the config did not violate | Reasoning based on LSTO at the 100 ms spec minimum plus missed connection events |
| Duplicate thresholds | Only the 0.65–0.85 ambiguous band | Full mapping for every similarity range |
| Compliance floor | Value not given | Floor = 0.65 (always Critical tier) |
| Eval set | 30 cases | 60 cases, targets stated as counts |
| Cycle-time band | 70–85% (PR-103 at 88% broke it) | 75–90% |
| Jira | Mock only | Mock by default, optional push to a Jira Cloud Free demo site |
| Build tooling | Antigravity, c:\\Antigravity | Claude Code on the web, GitHub repo, CLAUDE.md, PROGRESS.md |

## 1. Executive overview

The Wireless QA Intelligence Platform is an interview-ready showcase of AI-driven semiconductor QA that uses only public specs and synthetic data. It chains four capabilities behind one dashboard: code-change-driven regression selection, simulated wireless test execution, RAG-assisted root-cause analysis, and gated Jira defect triage.

**Architectural stance**

- **Orchestrated, not a swarm.** A deterministic PipelineOrchestrator runs 4 specialized agents and 2 deterministic tool services in a fixed order. Every handoff is a typed Pydantic contract.
- **Deterministic first, LLM second.** Regex and state-machine parsers extract HCI status codes, timings and assert lines before any LLM sees the data. Parsed facts are immutable downstream.
- **Zero hardware, zero IP risk.** Public Bluetooth Core Spec rules, synthetic C/header PR diffs and synthetic HCI/PTA logs. Runs on a laptop or in a cloud sandbox.

**Three-tier LLM router**

1. **OpenAI** (primary): PR risk review, RCA synthesis, Jira drafting.
2. **Gemini free tier** (fallback): used when OpenAI errors, times out or is rate-limited. The free tier has tight per-minute limits, so it is a fallback, not a primary.
3. **Offline deterministic** (always available): BM25 retrieval and rule templates. No key or network needed.

Every evaluation gate is measured in Offline mode, so results repeat exactly. Live modes must emit the same contracts and pass the same guardrails; their text will vary run to run. The demo never breaks, because any failure drops to the next tier.

## 2. Agent roster

The platform has 1 deterministic orchestrator, 4 LLM-assisted agents and 2 deterministic tool services. Data crosses every boundary as a typed contract (I1–I6).

&#91;embedded content: Agent roster and handoffs · I1–I6\]

Read it left to right along the top row, then right to left along the bottom: facts are fixed by code before any agent reasons, and nothing reaches Jira without the verifier.

| Component | Type | Responsibilities | Module |
| --- | --- | --- | --- |
| PipelineOrchestrator | Deterministic coordinator | Runs stages in fixed order, validates each contract, records timing, tokens and router tier, falls back on errors | `src/orchestrator.py` |
| DiffRiskAgent | Agent 1 (rules + LLM) | Parses C/H diffs, maps symbols to BT/Coex/RF subsystems, scores R(t), applies compliance floor, writes per-test rationale | `src/agents/diff_risk.py` |
| WirelessSimRunner | Deterministic tool | Runs selected tests on a simulated testbed, injects HCI/PTA/assert faults, writes raw logs | `src/tools/sim_runner.py` |
| LogParsers | Deterministic tool | Regex/state-machine parsing of 3 log formats into frozen FailureFacts | `src/tools/log_parsers.py` |
| LogTriageRCAAgent | Agent 2 (RAG) | Retrieves spec clauses and similar Jiras, classifies NEW / DUPLICATE / AMBIGUOUS, writes cited RCA | `src/agents/triage_rca.py` |
| JiraCopilotAgent | Agent 3 (author) | Turns I4 + I3 into a structured ticket with repro steps, evidence and duplicate links | `src/agents/jira_copilot.py` |
| GuardrailVerifierAgent | Agent 4 (verifier) | Audits every claim against I3 and KB text, applies the confidence gate, runs the eval suite | `src/agents/verifier.py` |

## 3. Interfaces and typed contracts

Every handoff is one of six Pydantic models in `src/schemas.py`; no stage runs until its input validates. The class names below are canonical and must be used everywhere: code, UI labels, tests and docs.

| ID | Class name | Producer → Consumer | Required fields | Failure policy |
| --- | --- | --- | --- | --- |
| I1 | `PRDiffPayload` | Dashboard / CLI → DiffRiskAgent | `pr_id`, `changed_files[]`, `diff_hunks[]`, `author_notes` | Empty or unparsable diff halts with a validation error |
| I2 | `SelectedTestPlan` | DiffRiskAgent → WirelessSimRunner | `selected_test_ids[]`, `deferred_test_ids[]`, `skipped_count`, `scores{test_id: risk_score}`, `rationale{test_id: str}`, `est_box_hours_full`, `est_box_hours_selected`, `llm_mode_used` | LLM failure: static + history scores still emit a valid plan |
| I3 | `FailureFacts` | LogParsers → LogTriageRCAAgent | `test_id`, `subsystem`, `hci_status_code`, `hci_status_name`, `conn_interval_ms`, `peripheral_latency`, `supervision_timeout_ms`, `rssi_dbm`, `pta_denials_per_s`, `assert_location` (nullable), `raw_log_path`, `log_line_refs[]` | Frozen model (`frozen=True`); downstream cannot mutate it |
| I4 | `RCATriageAssessment` | LogTriageRCAAgent → JiraCopilotAgent | `classification` (NEW\_DEFECT, DUPLICATE, AMBIGUOUS), `root_cause_hypothesis`, `spec_citations[]` (chunk\_id + quoted text), `duplicate_candidates[]` (jira\_id, similarity, status), `confidence`, `confidence_breakdown` | Retrieval failure: classification = AMBIGUOUS, confidence = 0 |
| I5 | `DraftJiraTicket` | JiraCopilotAgent → GuardrailVerifierAgent | `summary`, `priority`, `severity`, `component`, `repro_steps[]`, `evidence_block`, `linked_issue_id` (nullable), `claims[]` | Never sent to Jira without passing I6 |
| I6 | `VerifiedTriageResult` | GuardrailVerifierAgent → Dashboard / Jira adapter | `gate_status` (READY\_FOR\_FILING, NEEDS\_ENGINEER\_TRIAGE), `citation_check_passed`, `violation_reasons[]`, `approved_ticket` (nullable), `audit_trail[]` | Any violation forces NEEDS\_ENGINEER\_TRIAGE |

**Example handoff for PR-101 (I3 → I4 → I6)**

```json
// I3 FailureFacts — emitted by LogParsers, frozen
{
  "test_id": "TC_BLE_CONN_0412",
  "subsystem": "BLE_ACL_LINK",
  "hci_status_code": "0x08",
  "hci_status_name": "Connection Timeout",
  "conn_interval_ms": 7.5,
  "peripheral_latency": 0,
  "supervision_timeout_ms": 100.0,
  "rssi_dbm": -84,
  "pta_denials_per_s": 19,
  "assert_location": null,
  "raw_log_path": "runs/PR-101/TC_BLE_CONN_0412/hci.log",
  "log_line_refs": [412, 418, 431]
}

// I6 VerifiedTriageResult (includes the I4 and I5 content it audited)
{
  "classification": "NEW_DEFECT",
  "confidence": 0.9541,
  "confidence_breakdown": {"retrieval": 0.8853, "grounding": 1.0, "rule_agreement": 1.0},
  "spec_citations": [{
    "chunk_id": "core_v4_partE_7.8.12",
    "text": "Supervision_Timeout: Time = N × 10 ms, Range 0x000A to 0x0C80, Time Range 100 ms to 32 s."
  }],
  "root_cause_hypothesis": "The test ended with HCI status 0x08 (Connection Timeout). The link supervision timeout is at the spec minimum of 100 ms. At a 7.5 ms connection interval this tolerates only about 13 consecutive missed connection events. RSSI of -84 dBm leaves little receive margin, so packets are missed. 19 PTA denials per second starve Bluetooth of connection events.",
  "duplicate_candidates": [{"jira_id": "WCONN-418", "similarity": 0.46, "status": "Closed - Different Root Cause"}],
  "citation_check_passed": true,
  "gate_status": "READY_FOR_FILING",
  "approved_ticket": {
    "summary": "[BLE/ACL] 0x08 Connection Timeout: LSTO at 100 ms minimum under -84 dBm RSSI and PTA denial spike",
    "priority": "P1-High",
    "component": "FW-BLE-Controller"
  }
}
```

The spec text in the example must be re-checked against the actual Core Spec PDF when the knowledge base is built; the KB stores the exact clause text and its section number.

**Guardrail rules (GuardrailVerifierAgent)**

The gate is forced to NEEDS\_ENGINEER\_TRIAGE when any of these hold:

1. A claim in I5 cites an error code, number or value that is not in I3.
2. A spec citation's text does not appear verbatim in a retrieved KB chunk.
3. `confidence` < 0.80.
4. Classification is AMBIGUOUS (top duplicate similarity between 0.65 and 0.85).

Each failure adds one plain-English line to `violation_reasons[]`, which the UI shows as is.

**Confidence formula (identical in Live and Offline modes)**

```latex
\text{confidence} = 0.4 \cdot \text{retrieval} + 0.4 \cdot \text{grounding} + 0.2 \cdot \text{rule\_agreement}
```

- retrieval: BM25 score of the highest-scoring cited spec chunk, mapped to 0–1 by `1 - exp(-score / 14)` (embedding scores, if used in Live mode, are mapped the same way).
- grounding: share of I5 `claims[]` that the verifier can trace to I3 or a KB chunk. The triage agent writes a preliminary I4 confidence (grounding = share of its citations found verbatim in the KB); the verifier recomputes the final value over the I5 claims and that is the value in I6.
- rule\_agreement: 1.0 if the rule-based classifier agrees with the agent's classification, 0.5 if not.

The LLM never sets confidence itself.

## 4. Working model

### 4.1 Risk scoring of the 1,200-test catalog

DiffRiskAgent scores every catalog test with a transparent composite R(t) between 0 and 1, then applies an optional LLM adjustment.

```latex
R(t) = 0.45 \cdot D(t) + 0.25 \cdot H(t) + 0.15 \cdot E(t) + 0.15 \cdot C(t)
```

| Term | Name | Definition |
| --- | --- | --- |
| D(t) | DependencyMatch | 1.0 if the test covers a changed function; 0.6 if it covers the changed file only; 0.3 if same subsystem only; else 0. From `data/dependency_map.json` (symbol → subsystem → tests). |
| H(t) | HistoricalFailRate | Failures in last 30 runs ÷ 30, from `historical_runs.sqlite`. |
| E(t) | RecencyBoost | 1.0 if the test failed in the last 7 days, 0.5 if in the last 30 days, else 0. |
| C(t) | SubsystemCriticality | Fixed weight per subsystem: Coex/PTA 1.0, BLE link layer 0.9, GATT 0.7, others 0.5. |

**LLM adjustment.** In Live mode the LLM reviews the diff hunks and may raise or lower R(t) by at most 0.10 per test, with a one-line reason. Offline mode skips this step.

**Tiers**

- Critical, R(t) ≥ 0.65: run on the PR.
- Medium, 0.35 ≤ R(t) < 0.65: defer to the nightly gate.
- Low, R(t) < 0.35: skip, with the rationale logged.

**Compliance floor.** Tests tagged `mandatory_oem_compliance` or linked to an escaped field defect get R(t) = max(R(t), 0.65), so they always run.

### 4.2 Duplicate classification thresholds

| Top similarity to a past Jira | Classification |
| --- | --- |
| ≥ 0.85 | DUPLICATE (link to that Jira) |
| 0.65 to < 0.85 | AMBIGUOUS (gate forces engineer triage) |
| < 0.65 | NEW\_DEFECT |

### 4.3 Demo scenarios

| Scenario | Simulated PR diff | DiffRiskAgent output (I2) | End-to-end outcome |
| --- | --- | --- | --- |
| PR-101: BLE supervision timeout tweak | `hci_acl.c` sets LSTO to 100 ms | 168 / 1,200 tests (14%), 85% box time saved | Injects 0x08 under -84 dBm and PTA denials; RCA cites LSTO minimum; READY\_FOR\_FILING |
| PR-102: BT/Wi-Fi PTA priority change | `pta_arbiter.c` Wi-Fi TX grant window | 214 / 1,200 (18%), 82% saved | A2DP glitch + 19 PTA denials/s; matches WCONN-312 at 0.87; DUPLICATE |
| PR-103: GATT MTU buffer refactor | `ble_gatt_server.c` ATT MTU allocation | 142 / 1,200 (12%), 88% saved | Null-deref assert on 512-byte write; P1 draft; top match WCONN-355 at 0.72, AMBIGUOUS; NEEDS\_ENGINEER\_TRIAGE |

### 4.4 Synthetic telemetry parsed into I3

- **HCI / btsnoop-style text logs:** command and event sequences such as HCI\_LE\_Create\_Connection, Disconnection Complete with 0x08 (Connection Timeout), and 0x3E (Connection Failed to be Established).
- **BT/Wi-Fi coexistence streams:** PTA request/grant lines, 2.4 GHz duty cycle, SCO/ACL retransmission spikes, throughput drops.
- **Firmware crash dumps:** program counter, task name, assert file and line, heap watermark.

All three formats are plain text with a documented grammar in `data/log_formats.md`, so parsers are tested against exact expected values.

## 5. Golden evaluation harness

The harness runs 60 labelled synthetic cases in Offline mode and reports pass/fail per gate; `pytest tests/eval` fails the build if any gate misses. Targets are counts, so one case cannot hide behind a percentage.

| Dimension | Cases | Metric | Target gate | How it is checked |
| --- | --- | --- | --- | --- |
| Test selection recall | 20 PR + injected-fault pairs | Selected subset contains the test that catches the fault | ≥ 19 / 20 | Replay each PR vs the full 1,200-test baseline |
| Cycle-time savings | Same 20 pairs | Selected box hours vs full suite | Median 75–90% saved | Compare `est_box_hours_selected` to `est_box_hours_full` |
| Fact extraction | 15 synthetic logs (5 per format) | Exact match on status code, subsystem, assert file:line, timings | 15 / 15 | Parser unit tests against labelled expected JSON |
| Duplicate triage | 20 labelled failures (8 DUPLICATE, 8 NEW, 4 AMBIGUOUS) | Correct class | ≥ 17 / 20 and no DUPLICATE labelled NEW | Compare to labels |
| Citation grounding | 5 adversarial drafts with planted fake codes or clauses, plus every draft above | Fabrications caught | 5 / 5 caught; 0 ungrounded claims in READY\_FOR\_FILING | Claim-to-I3/KB audit |

The 5 adversarial drafts prove the verifier works: each contains one invented error code or misquoted spec clause, and each must end as NEEDS\_ENGINEER\_TRIAGE with the right violation reason.

A separate, optional `make eval-live` runs the same cases through OpenAI/Gemini and reports the same table. It is informational only and never gates the build.

## 6. Tech stack, LLM router and Jira

### 6.1 Stack (decided)

| Layer | Choice |
| --- | --- |
| Language | Python 3.11+ |
| Contracts | Pydantic v2 |
| UI | Streamlit multi-page app, Plotly charts |
| Storage | SQLite (history), JSON files (catalog, Jira index, eval set) |
| Retrieval | `rank_bm25` offline; optional OpenAI embeddings in Live mode |
| LLM SDKs | `openai`, `google-genai` |
| Jira | `requests` against Jira Cloud REST API v3 |
| Tests | `pytest`, `pytest-cov`; `ruff` for lint |
| Packaging | `pyproject.toml`, `Makefile` targets: `test`, `eval`, `eval-live`, `demo` |

### 6.2 DualModeLLMRouter (three tiers)

One class, `src/llm_router.py`, exposes `complete(task, prompt, schema)` and returns a validated Pydantic object plus the tier used.

1. **OpenAI** if `OPENAI_API_KEY` is set and `LLM_MODE` is not `offline`. Model name comes from config (`OPENAI_MODEL`), never hard-coded.
2. **Gemini** if OpenAI errors, times out (15 s) or returns output that fails schema validation, and `GEMINI_API_KEY` is set. Model from `GEMINI_MODEL`. Back off on rate-limit errors; the free tier has low per-minute limits.
3. **Offline** rule templates and BM25 otherwise.

Every call records tier, latency, token count and fallback reason, shown in the dashboard's Agent Trace Inspector. `LLM_MODE=offline` forces tier 3 for tests and evals.

### 6.3 Jira integration

Jira Cloud's Free plan costs nothing for up to 10 users and includes REST API access, so a real demo project is feasible.

- **Default: mock adapter.** `MockJiraAdapter` writes approved tickets to `runs/jira_outbox/*.json` and shows them in the UI. Used by all tests.
- **Optional: live adapter.** `JiraCloudAdapter` posts to `POST /rest/api/3/issue` using your Atlassian email plus an API token. It runs only when `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` and `JIRA_PROJECT_KEY` are set and the user clicks **File to Jira** on a READY\_FOR\_FILING ticket. Nothing is ever filed automatically.
- **Setup you do once:** create a free Atlassian site, add a project with key `WCONN`, create an API token in your Atlassian account settings. The project needs a Priority field on its create screen.

### 6.4 Secrets

Keys live only in environment variables: a local `.env` (git-ignored, with a committed `.env.example`) or the Claude Code cloud environment's settings. No key is ever written to code, logs or test fixtures.

## 7. Repository layout

One private GitHub repo, `multiagenttestorchestrator_Wireless`, with Unix-style paths so it builds the same in the Claude Code cloud sandbox and on your laptop.

```
multiagenttestorchestrator_Wireless/
├── CLAUDE.md                 # rules Claude Code reads every session
├── PROGRESS.md               # phase checklist + handoff notes
├── docs/
│   ├── DESIGN.md             # this document (living)
│   └── DESIGN_v3_original.md # v3 as received, untouched
├── README.md
├── pyproject.toml
├── Makefile                  # test, eval, eval-live, data, data-check, lint, demo, ci
├── .env.example
├── .github/workflows/ci.yml  # lint, test, data-check, eval
├── data/                     # all generated with fixed seeds and committed
│   ├── test_catalog.json         # 1,200 tests
│   ├── dependency_map.json       # symbol/file -> tests
│   ├── historical_runs.sqlite    # 36,000 rows (30 runs x 1,200 tests)
│   ├── bt_specs_kb/              # 26 spec chunks, one JSON per clause (23 verified against the public spec, 3 not; see O-1)
│   ├── jira_history.json         # 20 synthetic past Jiras (WCONN-*)
│   ├── log_formats.md            # grammar for the 3 synthetic log formats
│   ├── golden_logs/              # 15 labelled logs for the fact-extraction gate
│   ├── eval_prs/PR-E01..E17/     # 17 extra PR + fault pairs
│   └── golden_eval_set.json      # 60 labelled cases
├── sample_prs/                   # PR-101, PR-102, PR-103 (change.diff + meta.json)
├── scripts/                      # gen_data, gen_golden, archetypes, kb_chunks, generate_all, list_models, eval_live
├── src/
│   ├── schemas.py                # I1-I6 Pydantic models
│   ├── config.py                 # env vars, thresholds, weights
│   ├── data_access.py            # loaders for the generated data
│   ├── diff_parser.py            # unified diff -> PRDiffPayload (I1)
│   ├── hci_codes.py              # HCI status names
│   ├── llm_router.py             # OpenAI -> Gemini -> Offline
│   ├── orchestrator.py           # PipelineOrchestrator FSM
│   ├── retrieval.py              # BM25 over KB + Jira index, hybrid similarity
│   ├── evaluation.py             # 60-case golden harness
│   ├── agents/                   # diff_risk, triage_rca, jira_copilot, verifier
│   ├── tools/                    # sim_runner, log_parsers
│   └── integrations/jira_adapter.py   # Mock + JiraCloud adapters
├── app/                          # Streamlit: Home + pages/ (Agent Trace, Suite Diff, Jira Review, KPI Scorecard)
└── tests/
    ├── unit/
    └── eval/
```

All generated data uses fixed random seeds, so regenerating it gives identical files and identical eval results.

## 8. Claude Code build plan

The build runs as 11 small sessions in Claude Code on the web against the GitHub repo. Each session does one phase, ends with passing tests, updates PROGRESS.md and opens a pull request you merge. If a session stops mid-way, the next one reads PROGRESS.md and resumes, so no work is lost the way it was in Antigravity.

### 8.1 One-time setup (you)

1. Create the empty private repo `github.com/sweetdsp/multiagenttestorchestrator_Wireless`.
2. Connect it in Claude Code on the web and create a cloud environment for it.
3. In the environment settings, add `OPENAI_API_KEY` and `GEMINI_API_KEY` (optional during build; all tests run offline). Allow outbound network to `api.openai.com`, `generativelanguage.googleapis.com` and your `*.atlassian.net` site only if you want live calls from the sandbox.
4. Add this document to the repo as `docs/DESIGN.md` (export this doc as Markdown).
5. Run the demo itself on your laptop: `git clone`, `pip install -e .`, `make demo`. Streamlit Community Cloud can also host it free from the GitHub repo if you want a shareable URL.

### 8.2 CLAUDE.md (committed in Phase 0)

```markdown
# Wireless QA Intelligence Platform — rules for Claude Code

Design source of truth: docs/DESIGN.md. If code and design disagree, stop and ask.

## Every session
1. Read PROGRESS.md first. Work only on the phase marked NEXT.
2. Finish with: `make test` green, PROGRESS.md updated (done items, notes, next step), one PR.
3. Keep the session small. If the phase is too big, finish a coherent part, record exactly where you stopped in PROGRESS.md, and open the PR.

## Hard rules
- Contract class names are exactly: PRDiffPayload, SelectedTestPlan, FailureFacts, RCATriageAssessment, DraftJiraTicket, VerifiedTriageResult.
- FailureFacts is frozen. No agent or LLM output may change its values.
- Tests and evals run with LLM_MODE=offline. Never call a real API in tests.
- Never commit secrets. Read keys only from environment variables.
- Thresholds and weights live in src/config.py, not inline.
- All generated data uses fixed seeds.
- Jira live filing happens only through an explicit UI click.
```

### 8.3 Phases

| Phase | Scope | Acceptance test |
| --- | --- | --- |
| 0 | Repo skeleton: pyproject, Makefile, CLAUDE.md, PROGRESS.md, .env.example, empty packages, CI workflow running `make test` | `make test` passes (0 tests OK); GitHub Actions green |
| 1 | `schemas.py` (I1–I6) and `config.py` | Unit tests: valid and invalid payloads per contract; FailureFacts mutation raises |
| 2 | Data generators: 1,200-test catalog, dependency map, history SQLite, 3 sample PRs, Jira history, spec KB chunks | Re-running generators produces byte-identical files; counts match the design |
| 3 | DiffRiskAgent (offline path) | PR-101/102/103 select 168/214/142 tests; compliance tests always selected |
| 4 | WirelessSimRunner + LogParsers, 3 log formats | 15 / 15 parser cases exact match |
| 5 | `retrieval.py` (BM25) and DualModeLLMRouter | Router falls back correctly with mocked OpenAI and Gemini failures; offline is default in tests |
| 6 | LogTriageRCAAgent + JiraCopilotAgent | PR-101 NEW\_DEFECT, PR-102 DUPLICATE of WCONN-312, PR-103 AMBIGUOUS |
| 7 | GuardrailVerifierAgent + PipelineOrchestrator | Full PR-101 run end to end; 5 / 5 adversarial drafts blocked |
| 8 | 60-case golden set + eval harness + report | `make eval` meets every Section 5 gate |
| 9 | Streamlit dashboard: run PR, agent trace, suite diff, Jira review, KPI scorecard | App starts with `make demo`; smoke test loads every page |
| 10 | Jira Cloud adapter + 5-minute demo script in README | Mocked HTTP test for the adapter; one manual filing to your WCONN project |

### 8.4 Prompt to start each session

Paste this into Claude Code, changing only the phase number:

```
Read CLAUDE.md, PROGRESS.md and docs/DESIGN.md (Sections 3–8).
Implement Phase N exactly as described in Section 8.3.
Write the tests first, then the code. Run `make test` until green.
Update PROGRESS.md and open a PR titled "Phase N: <scope>".
If anything in the design is ambiguous, list the question in PROGRESS.md under
"Open questions" and choose the simplest option that keeps the contracts intact.
```

### 8.5 5-minute interview walkthrough

1. Trigger PR-102 and show DiffRiskAgent cutting 1,200 tests to 214, with per-test reasons.
2. Run WirelessSimRunner and open the frozen FailureFacts (I3).
3. Watch LogTriageRCAAgent match WCONN-312 at 0.87 and mark DUPLICATE.
4. Switch to PR-103 and show the verifier routing an AMBIGUOUS match to engineer triage, with its reason.
5. Show the 60-case scorecard and the router trace (OpenAI, Gemini or Offline per call).
6. File PR-101's approved ticket to the live Jira demo project.

## 9. Sign-off checklist

- [ ] Agent roster, names and the 2-service tool layer are how I would explain them in an interview
- [ ] Contracts I1–I6 and their canonical class names are final
- [ ] Risk weights, tiers, compliance floor 0.65 and duplicate thresholds are acceptable
- [ ] PR-101 reasoning (LSTO at 100 ms minimum) reads right to a BT expert
- [ ] 60-case eval set and count-based targets are acceptable
- [ ] LLM order OpenAI → Gemini → Offline confirmed
- [ ] Jira: free Atlassian site with project key WCONN will be created
- [ ] GitHub repo created and connected to Claude Code on the web

**Decisions**

- **Repo:** private, `github.com/sweetdsp/multiagenttestorchestrator_Wireless`.
- **OpenAI model:** the best current general model, run in a token-optimised way. The model name lives only in `OPENAI_MODEL`; Phase 5 checks OpenAI's current model list and sets the default then, so the doc never goes stale.
- **Token budget rules** (enforced in `llm_router.py`):
  - Agents receive FailureFacts and retrieved chunks only, never raw logs or full diffs.
  - Structured outputs (JSON schema), so no tokens go on free-text parsing or retries.
  - Hard `max_tokens` per task: risk review 300, RCA 600, Jira draft 500.
  - Stable system prompts placed first so OpenAI prompt caching applies.
  - Responses cached on disk by input hash, so demo replays cost nothing.
  - Per-run token and cost totals shown in the dashboard.

## 11. Implementation log

### Phase 0: skeleton
`pyproject.toml`, `Makefile` (`test`, `eval`, `eval-live`, `data`, `data-check`, `lint`, `demo`, `ci`), `CLAUDE.md`, `PROGRESS.md`, `.env.example`, GitHub Actions workflow running lint, tests, data-check and eval.

### Phase 1: contracts and config
`src/schemas.py` holds I1–I6 with the canonical class names; `src/config.py` holds every threshold, weight and path. Design values are asserted in `tests/unit/test_schemas.py` so a silent config change fails the build.

### Phase 2: deterministic data
Generated by `python -m scripts.generate_all` (seed `20261214`, reference date 2026-12-01, one history run per day, run 1 = yesterday).

| File | Contents |
| --- | --- |
| `data/test_catalog.json` | 1,200 tests over 8 subsystems: COEX_PTA 220, BLE_ACL_LINK 260, BLE_GATT 180, BLE_SMP 120, BT_A2DP 140, HCI_TRANSPORT 100, RF_PHY 100, POWER_MGMT 80. 36 tests are `mandatory_oem_compliance`, 10 are linked to escaped field defects (so 46 tests hit the compliance floor) |
| `data/historical_runs.sqlite` | 36,000 rows: `runs(test_id, run_index 1..30, run_date, status)` |
| `data/dependency_map.json` | `symbols` (function → tests) and `files` (file → tests) |
| `data/bt_specs_kb/*.json` | 26 spec chunks, one per clause |
| `data/jira_history.json` | 20 synthetic past tickets, including the anchors WCONN-312 (PTA/A2DP), WCONN-418 (BLE 0x08, different root cause), WCONN-355 (GATT null-deref assert) |
| `sample_prs/PR-10x/` | `change.diff` and `meta.json` (fault spec and expected outcome) |
| `data/eval_prs/PR-E01..E17/` | 17 more PR + injected-fault pairs for the golden selection gates |

**Calibration.** The selected counts in Section 4.3 are not hand-set: the generator plants recent-failure history and function-level coverage until the real scoring code returns exactly 168, 214 and 142 critical tests. `tests/unit/test_diff_risk.py` re-checks this on every run. Regenerating the data reproduces every file byte for byte (SQLite is compared by content because its header embeds the SQLite library version).

**Designed miss.** PR-E17 changes a function the dependency map does not know (a stale map). Its fault test is reachable only at file level, so it scores below the Medium tier and the selection gate honestly loses one case (19 / 20, the gate minimum).

### Phase 3: DiffRiskAgent (offline path)
`src/agents/diff_risk.py` implements R(t) exactly as Section 4.1 (weights from `config.RISK_WEIGHTS`). Rationale per test is `D=…; H=…; E=…; C=…; R=…` plus the compliance-floor note. In Live mode the LLM adjustment is clamped to ±0.10 and can never push a compliance-floor test below 0.65.

### Phase 4: WirelessSimRunner + LogParsers
`src/tools/sim_runner.py` renders the three log formats and writes `runs/<PR>/<test_id>/{hci,pta,crash}.log` for every executed test (passing tests get a short clean log). The PR's fault is injected only into the named fault test, and only if that test was selected, so a selection miss shows up as "no failure observed". `src/tools/log_parsers.py` parses the formats with regex and small state machines and merges them per test into a frozen FailureFacts. The grammar is documented in `data/log_formats.md`.

Decisions made while building:
- HCI units are converted at parse time (interval x 1.25 ms, supervision timeout x 10 ms), so PR-101's facts read exactly like the Section 3 example, including `log_line_refs = [412, 418, 431]`.
- A test counts as failed when the crash dump, the HCI log or the PTA stream marks a failure, checked in that order; the failing log supplies `raw_log_path` and `log_line_refs`. `0x00` and `0x16` disconnect reasons are benign.
- `pta_denials_per_s` is the peak count of `PTA_DENY` events in any whole second, `retransmissions` the peak of SCO + ACL retransmissions over the STAT windows.
- Symptom tags the parsers emit as evidence: `a2dp_glitch`, `crash`, `null_deref`, `large_write` (last ATT write ≥ 256 bytes). Numeric tags such as `low_rssi` or `pta_high` are derived later, in the failure signature (Phase 5).
- Fact-extraction gate: 15 golden logs (5 per format) in `data/golden_logs/`; expected values come from the generator parameters, never from the parser. All 15 match exactly.

### Phase 5: retrieval and DualModeLLMRouter
**Retrieval (`src/retrieval.py`).** `rank_bm25` indexes the 26 KB chunks and the Jira tickets. A failure signature is a set of tags built by one function for both new failures and past tickets: `sub:<subsystem>`, `hci:<code>`, `assert:<file>`, and derived tags `pta_high` (≥ 10 denials/s), `low_rssi` (≤ -80 dBm), `short_lsto` (≤ 200 ms), `min_interval` (≤ 10 ms), `high_retx` (≥ 50), `throughput_drop` (≤ 500 kbps) plus the parser's symptom tags. Thresholds are in `config.SIGNATURE_THRESHOLDS`.

**Duplicate similarity** = 0.5 x Jaccard(signature tags) + 0.5 x TF-IDF cosine of the profile text, computed on a BM25 shortlist of 5 tickets. The Section 4.2 thresholds (0.85 / 0.65) apply to this number. Measured on the three demo PRs:

| PR | Top ticket | Similarity | Class |
| --- | --- | --- | --- |
| PR-101 | WCONN-418 | 0.46 | NEW_DEFECT |
| PR-102 | WCONN-312 | 0.87 | DUPLICATE |
| PR-103 | WCONN-355 | 0.72 | AMBIGUOUS |

(These replace the v3 target values 0.42 / 0.91 / 0.74, which were illustrative; the synthetic tickets are tuned so each demo lands in its intended band with margin: PR-102 clears the 0.85 line by 0.02, PR-101 sits 0.19 under 0.65.)

**Retrieval confidence input.** BM25 scores are mapped to 0..1 by `1 - exp(-score / 14)` (`config.BM25_NORMALISATION_SCALE`). The mapping is monotonic and deterministic, so the `retrieval` term of the confidence formula is reproducible.

**Router (`src/llm_router.py`).** `complete(task, prompt, schema, offline=fn)` returns a validated Pydantic object, the tier used and the fallback reason. Behaviour as built:
- `LLM_MODE=offline` (the default, forced in tests) returns tier 3 immediately.
- OpenAI is tried only when both `OPENAI_API_KEY` and `OPENAI_MODEL` are set; Gemini likewise with `GEMINI_API_KEY` / `GEMINI_MODEL`. A missing key or model name is recorded as the fallback reason, not an error.
- Failures that drop a tier: any exception, the 15 s timeout, and output that fails schema validation. Gemini retries up to 2 times with exponential back-off (2 s, 4 s) on 429 / RESOURCE_EXHAUSTED.
- Hard `max_tokens` per task (risk_review 300, rca 600, jira_draft 500) come from `config.MAX_TOKENS`; the system prompt is a stable constant sent first so OpenAI prompt caching applies; live answers are cached on disk by hash of (task, tier, model, system, prompt, schema), so a demo replay costs nothing.
- Every call appends a `TraceEntry` (tier, model, latency, tokens in/out, cost, cached, fallback reason); `totals()` feeds the dashboard.
- `python -m scripts.list_models` lists the models your keys can use, which is how the `OPENAI_MODEL` default is chosen at setup time (Open item O-2).

### Phase 6: LogTriageRCAAgent and JiraCopilotAgent
**Classification is always rule-based.** The class in I4 comes from the Section 4.2 thresholds applied to the top similarity. In Live mode the LLM also proposes a class (`agent_classification`); disagreement does not change the class, it lowers `rule_agreement` to 0.5 and therefore the confidence. This keeps the AMBIGUOUS band authoritative.

**Offline RCA.** The hypothesis is assembled from fact-driven clauses. A clause that needs a spec chunk is emitted only if retrieval returned that chunk (BM25 top 8, plus the exact error-code clause `core_v1_partF_<code>` as a deterministic anchor), so the offline text can never cite what it did not retrieve. Each citation quotes the sentence of the chunk that best matches the clauses citing it, always a verbatim substring. The PR-101 hypothesis reproduces the design's reasoning: LSTO at the 100 ms spec minimum, 7.5 ms interval tolerating about 13 consecutive missed events (100 / 7.5, rounded down), -84 dBm RSSI and 19 PTA denials/s.

**Retrieval failure policy.** If BM25 retrieval raises or returns nothing, I4 is AMBIGUOUS with confidence 0.

**JiraCopilotAgent.** Claims in I5 are built by code from I3 and I4 (`hci_status`, `metric`, `assert_location`, `spec_quote`, `duplicate_ref`), so a genuine draft carries only traceable claims. Priority rule: any assert, or HCI status 0x08 / 0x3E / 0x3D, is P1-High (severity Major); everything else is P2-Medium (Minor). `linked_issue_id` is set only for DUPLICATE; an AMBIGUOUS match is shown in the evidence block but never linked. Component comes from `config.SUBSYSTEM_TO_COMPONENT`. In Live mode the LLM may rewrite only the summary and repro steps.

### Phase 7: GuardrailVerifierAgent and PipelineOrchestrator
**Claim tracing.** Each claim kind has its own check: `hci_status` equals the I3 code; `metric` equals the named I3 field numerically; `assert_location` equals I3; `spec_quote` names an existing chunk and the quote is a verbatim substring (whitespace-normalised) of it; `duplicate_ref` was among the retrieved candidates. Beyond claims, the verifier scans the free text (summary, evidence, repro steps, hypothesis) for hex codes and `WCONN-n` ids and requires each to trace to I3, a cited clause or a retrieved candidate. Numbers in prose are not scanned (derived values such as "about 13 events" are legitimate); numbers matter in structured claims.

**Gate.** The four Section 3 rules, each adding one plain-English line to `violation_reasons`; the audit trail records every check with pass/fail and detail. PR-101: confidence 0.96 (retrieval 0.91, grounding 1.0, rule agreement 1.0), READY_FOR_FILING. PR-102: DUPLICATE of WCONN-312, READY_FOR_FILING with the link. PR-103: top match WCONN-355 at 0.72 is AMBIGUOUS, so NEEDS_ENGINEER_TRIAGE with "Top duplicate WCONN-355 has similarity 0.72, inside the ambiguous band 0.65 to 0.85; an engineer must decide whether it is a duplicate."

**Adversarial drafts.** 5 labelled drafts (invented HCI code, invented RSSI, misquoted clause, invented clause id, invented duplicate reference) live in `data/golden_eval_set.json` and each ends NEEDS_ENGINEER_TRIAGE with the matching reason.

**Orchestrator.** `src/orchestrator.py` runs VALIDATE → DIFF_RISK → SIMULATE → PARSE → TRIAGE → DRAFT → VERIFY with a `StageRecord` (contract, status, ms, router tier, tokens, detail) per stage. An empty or unparsable diff halts at I1 with a validation message. A failing triage stage falls back to AMBIGUOUS / confidence 0. If the injected fault test was not selected, the run reports "fault not caught by the selected tests" instead of inventing a failure.

### Phase 8: golden set and evaluation harness
`data/golden_eval_set.json` holds the 60 labelled cases (20 selection pairs, 15 logs, 20 triage cases, 5 adversarial drafts); `src/evaluation.py` runs the five gates in Offline mode and `tests/eval/test_gates.py` asserts them, so `make eval` fails the build on any miss. Measured results (identical on every run):

| Dimension | Cases | Target gate | Result |
| --- | --- | --- | --- |
| Test selection recall | 20 | ≥ 19 / 20 | **19 / 20** (the designed miss PR-E17: stale dependency map, fault test scores R = 0.34, Low tier) |
| Cycle-time savings | same 20 | median 75–90% saved | **median 83.8%** (per-PR 79–96%) |
| Fact extraction | 15 | 15 / 15 | **15 / 15** |
| Duplicate triage | 20 (8 / 8 / 4) | ≥ 17 / 20 and no DUPLICATE labelled NEW | **19 / 20**, 0 DUPLICATE labelled NEW (TRI-DUP-8 scores 0.83 and is routed to an engineer as AMBIGUOUS, the safe direction) |
| Citation grounding | 5 adversarial + every pipeline draft | 5 / 5 caught; 0 ungrounded in READY | **5 / 5**; 0 ungrounded claims across 15 READY_FOR_FILING of 19 pipeline drafts |

Two misses are kept on purpose. A gate that cannot fail proves nothing, and each miss shows the system failing safe: a stale map loses a test the nightly full suite still runs, and a short ticket text sends a likely duplicate to a human instead of auto-linking it.

How the cases are built: selection pairs replay each PR through DiffRiskAgent and check that the fault-catching test is in the selected set; triage cases derive their facts from the same defect archetypes as the Jira history (DUPLICATE = an existing archetype with small jitter, AMBIGUOUS = an archetype with one or two signature changes, NEW = archetypes with no ticket) and are labelled by construction, not by running the classifier; the "0 ungrounded claims" check re-traces every claim of every READY draft with code that does not share the verifier's path.

`make eval-live` (`scripts/eval_live.py`) runs the three demo PRs in Live mode and prints the tier used per call. It is informational and never gates the build. **Open item O-2:** the sandbox's `OPENAI_API_KEY` returned 401 "key expired" from `scripts.list_models`, so no default model could be chosen. The router falls back with the reason "OPENAI_MODEL not set". Fix: create a new key, run `python -m scripts.list_models`, set `OPENAI_MODEL`.

### Phase 9: Streamlit dashboard
`make demo` serves `app/Home.py` plus four pages. A sidebar PR picker (3 demo PRs and the 17 eval PRs) runs the orchestrator once per PR and remembers the result for the browser session.
- **Home:** selected / deferred / saved metrics, the diff, and per failure: gate badge, classification, confidence breakdown, closest tickets.
- **Agent Trace:** per-stage table (contract, status, ms, router tier, tokens), router-call table, token and cost totals, and a contract inspector for I1–I6.
- **Suite Diff:** tier counts, box hours full vs selected, selection by subsystem, and a per-test table with the `D / H / E / C → R` rationale.
- **Jira Review:** audit trail, blocked or approved ticket, per-claim traced flag, and the **File to Jira** button, enabled only for READY_FOR_FILING.
- **KPI Scorecard:** the 5 gates over the 60 cases, per-PR savings chart (the designed miss in red), and the cases that missed.

`tests/unit/test_dashboard_smoke.py` loads every page headlessly with Streamlit's `AppTest`, and checks the PR-102 home view and the disabled button on PR-103.

### Phase 10: Jira adapters and demo script
`src/integrations/jira_adapter.py`: `MockJiraAdapter` writes `runs/jira_outbox/*.json`; `JiraCloudAdapter` posts to `/rest/api/3/issue` with basic auth (email + API token), an Atlassian Document Format description, the priority mapped through `config.PRIORITY_TO_JIRA`, labels for component and PR, and a `Duplicate` issue link for DUPLICATE tickets. Both adapters raise `NotApprovedError` for anything that is not READY_FOR_FILING, and the live adapter also refuses unless `confirmed=True`, which only the dashboard click passes. Errors never echo the token. Tests use a fake HTTP object, so no network is touched. The 5-minute walkthrough is in `README.md`.

### KB verification (post-merge, open item O-1)
Each Core chunk was compared with the public Core Spec HTML on bluetooth.com (Vol 4 Part E from 6.2; the rest from 5.4 and 6.2 Link Layer). Chunk text now copies clause sentences; `verified`, `verified_against`, `fidelity` (`verbatim` or `checked_paraphrase`) and `provenance` are stored per chunk. Findings:

| Chunk | Finding | Fix |
| --- | --- | --- |
| `core_v4_partE_7.8.12` | Section confirmed. The earlier single sentence merged two statements; the spec has a range table plus the sentence "The Supervision_Timeout in milliseconds shall be larger than (1 + Max_Latency) × Connection_Interval_Max × 2, where Connection_Interval_Max is given in milliseconds." | Chunk now holds both, verbatim. Golden quote `QUOTE_7812` and adversarial case ADV-3 (now larger to smaller) updated |
| `core_v4_partE_7.8.18` | Section confirmed. The "Controller shall reject" claim is not in the clause; the formula also includes Subrate_Factor | Rewritten from the clause |
| Vol 1 Part F error codes | Wording and codes confirmed; real subsections are 2.8, 2.19, 2.31, 2.34, 2.40, 2.56, 2.58, 2.59. The "40 s" figure for 0x22 and the "first connection event" wording for 0x3E were not in the spec | Replaced with the spec text; `section` fields made specific |
| `core_v6_partB_4.5.2` | Section confirmed; the formula now includes connSubrateFactor | Spec text copied. The "T / I missed events" count stays in the RCA agent as derived arithmetic |
| `core_v6_partB_4.5.7` | Wrong section: 4.5.7 is Sleep clock accuracy; Connection Update is 5.1.1 | `section` fixed, `chunk_id` kept as a stable key |
| `core_v6_partB_2.3` | Wrong section: 2.3 is the advertising PDU; sleep clock accuracy and window widening are 4.5.7 and 4.2.4 | `section` fixed |
| `core_v2_partB_4.4` | Wrong section: SCO and eSCO packets are 6.5.2 and 6.5.3 | `section` fixed, spec text copied |
| `core_v2_partB_8.6.8` | 8.6.8 is channel classification; the AFH text is in 2.3. Wi-Fi-avoidance wording was not spec text | `section` fixed, non-spec claims removed |
| `core_v3_partF_3.2.9` / `3.2.8` / `3.4.6` | 512-octet rule confirmed. The default ATT_MTU of 23 is in Vol 3 Part G 5.2.1, not Part F. "Prepare Queue Full" (0x09) confirmed | Rewritten from the clauses |
| `core_v3_partG_4.8` | 4.8 is Characteristic Value Read; write and notification are 4.9 and 4.10 | `section` fixed |
| `core_v3_partH_3.5` | The MIC and packet-counter sentence is link-layer encryption, not SMP; Pairing Confirm is 3.5.3 | Sentence removed |
| `core_v4_partA_h4`, `core_v4_partE_4.1` | Confirmed | Spec text copied |
| `core_v6_partA_rf`, `coex_pta_overview`, `a2dp_v1.3_sbc_streaming` | Not checked | Left `verified: false` with the reason in `provenance` |

`chunk_id` values were not renamed (tests, goldens and citations key on them); `section` is the authoritative location. Retrieval now cites the range sentence of 7.8.12 for the PR-101 RCA, which matches the "100 ms spec minimum" clause better. Gates are unchanged: selection 19/20, fact extraction 15/15, duplicate triage 19/20, citation grounding 5/5.

### Documentation added
`docs/USER_GUIDE.md` (usage) and `docs/ARCHITECTURE.md` (Mermaid flow, component, sequence, triage-gate, router and build diagrams), linked from the README. No behaviour changed.

`docs/DETAILED_DESIGN.md` adds a code-level design (contracts, orchestrator, every agent and tool, router, Jira adapters, worked examples with real snippets) and `docs/diagrams/system-architecture.{svg,png}` shows all agents, the orchestrator and the data flow in one image. The Phase 7 PR-101 confidence quoted above was corrected to the measured 0.96 (retrieval 0.91) after the KB verification changed the cited clause; no code changed.

### Static Vercel dashboard
`scripts/build_static.py` runs every sample and evaluation PR through the offline pipeline and writes `web/data.json` (deterministic; temp paths are rewritten to `runs/`). `web/index.html` renders the same five pages from it, and `web/vercel.json` declares a static site. `make web-check` (in `make ci`) fails if the committed snapshot is stale. Streamlit stays the full app (live LLM, real Jira filing); the static site's Jira button is a mock. Deploy with Vercel Root Directory set to `web`; a root-level deploy fails because `pyproject.toml` triggers Python detection.

### Citation fix (eSCO)
`core_v2_partB_4.4` now holds only the eSCO retransmission sentence (Vol 2 Part B 6.5.3). It had also held the SCO sentence "shall not be retransmitted", which the retransmission-spike clause then cited, which supports the point poorly. Gates unchanged.

### Streamlit Community Cloud readiness (open item O-5)
Added `requirements.txt` (kept equal to `pyproject.toml` dependencies by `tests/unit/test_deploy_files.py`), `.streamlit/config.toml`, `.streamlit/secrets.toml.example` and a git-ignore rule for real secrets. The app was run from a clean virtual environment built only from `requirements.txt`. `use_container_width=True` (removed by Streamlit after 2025-12-31) became `width="stretch"`, and the Streamlit floor is now 1.68, the version it was tested with. The deploy itself needs the owner's Streamlit account; steps are in USER_GUIDE section 13. A public app stays Offline.

**Not done in this build (needs you):** one real filing to your WCONN project. See Section 12.

## 12. Open items for the owner

| ID | Item | Why it is open | What to do |
| --- | --- | --- | --- |
| O-1 | Spec KB text | Done for 23 of 26 chunks (see Section 11, "KB verification"). Still `verified: false`: `core_v6_partA_rf` (Vol 6 Part A page could not be fetched), `coex_pta_overview` (IEEE 802.15.2 concept, not a Core clause), `a2dp_v1.3_sbc_streaming` (A2DP profile spec not fetched). Verification used the public HTML on bluetooth.com, not the licensed PDF; the section numbers differ between Core versions, so re-check if you cite a different version | Optional: check those 3 chunks, set `verified` to true in `scripts/kb_chunks.py`, `make data`, `make ci` |
| O-2 | Live LLM models | The sandbox `OPENAI_API_KEY` returned 401 (expired); no Gemini key was present. No model default is baked in | New key, `python -m scripts.list_models`, set `OPENAI_MODEL` / `GEMINI_MODEL`, then `make eval-live` (informational) |
| O-3 | Live Jira filing | Needs your Atlassian site and token | Follow the README steps and file PR-101 once |
| O-4 | Live-mode prompts | The Live prompts and schemas are tested only with mocked clients (no key worked in the sandbox) | Run `make eval-live` with working keys and review the traces |
| O-5 | Streamlit hosting | Optional shareable URL | Follow USER_GUIDE section 13 (repo is ready; needs your Streamlit login) |
