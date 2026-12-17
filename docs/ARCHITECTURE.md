# Architecture and flow diagrams

The diagrams are [Mermaid](https://mermaid.js.org/), which GitHub renders in the browser. Names match the code in `src/`. One-image view of every agent: [diagrams/system-architecture.png](diagrams/system-architecture.png); code-level walk-through: [DETAILED_DESIGN.md](DETAILED_DESIGN.md). For rationale see [DESIGN.md](DESIGN.md); for how to run it see [USER_GUIDE.md](USER_GUIDE.md).

## 1. End-to-end flow

A fixed pipeline run by `PipelineOrchestrator`. Each arrow carries a typed Pydantic contract (I1 to I6). Boxes with a double border are deterministic tools; they use no LLM.

```mermaid
flowchart LR
    PR["PR folder<br/>change.diff + meta.json"] -->|I1 PRDiffPayload| DR
    subgraph ORCH["PipelineOrchestrator (fixed order, stage failures recorded)"]
        direction LR
        DR["DiffRiskAgent<br/>R = 0.45 D + 0.25 H + 0.15 E + 0.15 C"]
        SIM[["WirelessSimRunner<br/>simulated HCI / PTA logs"]]
        LP[["LogParsers<br/>regex + state machines"]]
        TR["LogTriageRCAAgent<br/>BM25 + TF-IDF + rules"]
        JC["JiraCopilotAgent<br/>draft ticket + claims"]
        GV["GuardrailVerifierAgent<br/>claim-by-claim check"]
        DR -->|I2 SelectedTestPlan| SIM
        SIM -->|log files| LP
        LP -->|"I3 FailureFacts (frozen)"| TR
        TR -->|I4 RCATriageAssessment| JC
        JC -->|I5 DraftJiraTicket| GV
    end
    GV -->|I6 VerifiedTriageResult| UI["Streamlit dashboard"]
    UI -->|"explicit click only,<br/>READY_FOR_FILING only"| JIRA["Jira adapter<br/>Mock outbox (default) or Jira Cloud"]
```

## 2. Components and data

```mermaid
flowchart TB
    subgraph APP["app/ (Streamlit)"]
        H["Home"] --- P1["Agent Trace"] --- P2["Suite Diff"] --- P3["Jira Review"] --- P4["KPI Scorecard"]
    end
    subgraph CORE["src/"]
        ORCH2["orchestrator.py"]
        AG["agents/: diff_risk, triage_rca,<br/>jira_copilot, verifier"]
        TL["tools/: sim_runner, log_parsers"]
        RT["llm_router.py<br/>OpenAI, then Gemini, then Offline"]
        RE["retrieval.py<br/>BM25 + TF-IDF"]
        CF["config.py<br/>all thresholds and weights"]
        SC["schemas.py<br/>contracts I1 to I6"]
        EV["evaluation.py<br/>60-case golden gates"]
        JA["integrations/jira_adapter.py"]
    end
    subgraph DATA["data/ and sample_prs/ (generated, seeded, committed)"]
        D1["test_catalog.json<br/>1,200 tests"]
        D2["dependency_map.json"]
        D3["historical_runs.sqlite"]
        D4["bt_specs_kb/ (26 spec chunks)"]
        D5["jira_history.json (20 tickets)"]
        D6["golden_eval_set.json + golden_logs/ + eval_prs/"]
        D7["sample_prs/ PR-101, 102, 103"]
    end
    APP --> ORCH2
    ORCH2 --> AG
    ORCH2 --> TL
    AG --> RT
    AG --> RE
    AG --> CF
    AG --> SC
    RE --> D4
    RE --> D5
    AG --> D1
    AG --> D2
    AG --> D3
    TL --> D7
    EV --> ORCH2
    EV --> D6
    P3 --> JA
```

## 3. Sequence for one failing PR

```mermaid
sequenceDiagram
    actor U as User
    participant UI as Streamlit
    participant O as PipelineOrchestrator
    participant D as DiffRiskAgent
    participant S as WirelessSimRunner
    participant L as LogParsers
    participant T as LogTriageRCAAgent
    participant J as JiraCopilotAgent
    participant V as GuardrailVerifierAgent
    participant A as Jira adapter
    U->>UI: pick PR, Re-run pipeline
    UI->>O: run_pr_dir(PR folder)
    O->>D: PRDiffPayload (I1)
    D-->>O: SelectedTestPlan (I2)
    O->>S: plan + injected fault
    S-->>O: logs, failing tests
    O->>L: logs
    L-->>O: FailureFacts (I3, frozen)
    O->>T: facts
    T-->>O: classification, confidence, spec citations (I4)
    O->>J: facts + assessment
    J-->>O: DraftJiraTicket with claims (I5)
    O->>V: draft, facts, assessment
    V-->>O: VerifiedTriageResult, gate status (I6)
    O-->>UI: PipelineRun
    UI-->>U: results, trace, Jira Review
    U->>UI: click File to Jira
    UI->>A: file (only if READY_FOR_FILING)
    A-->>UI: ticket key or link to duplicate
```

## 4. Triage decision and gate

Classification is always rule-based. An LLM opinion can only change `rule_agreement` inside confidence; it cannot set the class or the confidence.

```mermaid
flowchart TD
    F["FailureFacts"] --> SIMI["similarity to Jira history<br/>0.5 Jaccard on signature tags + 0.5 TF-IDF cosine<br/>(over a BM25 shortlist)"]
    SIMI --> C{"top similarity"}
    C -->|">= 0.85"| DUP["DUPLICATE"]
    C -->|"0.65 to < 0.85"| AMB["AMBIGUOUS"]
    C -->|"< 0.65"| NEW["NEW_DEFECT"]
    DUP --> CONF
    AMB --> CONF
    NEW --> CONF
    CONF["confidence = 0.4 retrieval + 0.4 grounding + 0.2 rule_agreement"] --> VER{"Verifier"}
    VER -->|"every claim matches facts or a KB chunk,<br/>quotes verbatim, confidence >= 0.80,<br/>class not AMBIGUOUS"| READY["READY_FOR_FILING<br/>(new ticket, or link to duplicate)"]
    VER -->|"any ungrounded claim or altered quote,<br/>confidence < 0.80, or AMBIGUOUS"| ENG["NEEDS_ENGINEER_TRIAGE<br/>File button disabled, reasons shown"]
```

## 5. LLM router tiers

```mermaid
flowchart LR
    CALL["agent LLM call"] --> M{"LLM_MODE"}
    M -->|offline| T3
    M -->|live| T1["Tier 1: OpenAI<br/>OPENAI_MODEL"]
    T1 -->|"error or no key"| T2["Tier 2: Gemini free tier<br/>GEMINI_MODEL"]
    T2 -->|"error or no key"| T3["Tier 3: Offline<br/>BM25 + rule templates"]
    T3 --> OUT["response + trace<br/>(tier, tokens, latency)"]
    T1 --> OUT
    T2 --> OUT
```

Tests and the golden evaluation always force `offline`, so results repeat exactly.

## 6. Build and verification

```mermaid
flowchart LR
    GEN["scripts/ (seeded generators)"] -->|make data| FILES["data/ and sample_prs/"]
    FILES -->|make data-check| DRIFT{"any byte changed?"}
    FILES --> UT["make test<br/>112 unit tests, offline"]
    FILES --> EVAL["make eval<br/>5 gates over 60 cases"]
    LINT["make lint (ruff)"] --> CI
    UT --> CI["make ci<br/>(GitHub Actions)"]
    EVAL --> CI
    DRIFT --> CI
```

The five gates: selection recall (19 of 20 or better), median box time saved (75% to 90%), fact extraction (15 of 15), duplicate triage (17 of 20 or better, no DUPLICATE labelled NEW), citation grounding (5 of 5 fabrications caught, no ungrounded claim in a READY draft).

## 7. Two ways to run the dashboard

```mermaid
flowchart LR
    PIPE["Offline pipeline<br/>(PipelineOrchestrator)"] --> ST["Streamlit app (app/)<br/>run locally or on a Python host<br/>live LLM + real Jira filing"]
    PIPE -->|"make web<br/>scripts/build_static.py"| JSON["web/data.json<br/>snapshot of all 20 PRs"]
    JSON --> STATIC["web/index.html<br/>static dashboard, mock Jira button"]
    STATIC --> VERCEL["Vercel project<br/>Root Directory = web"]
```
