# Multi Agent Test Orchestrator — Wireless QA Intelligence Platform

Interview-ready showcase of AI-driven wireless (Bluetooth / Wi-Fi coexistence) QA, built on **public specs and synthetic data only**.
One dashboard chains four capabilities: code-change-driven regression selection, simulated wireless test execution,
RAG-assisted root-cause analysis, and gated Jira defect triage.

- **Orchestrated, not a swarm:** a deterministic `PipelineOrchestrator` runs 4 agents and 2 deterministic tool services in a fixed order; every handoff is a typed Pydantic contract (I1–I6).
- **Deterministic first, LLM second:** regex / state-machine parsers fix the facts before any LLM sees them (`FailureFacts` is frozen).
- **Three-tier LLM router:** OpenAI → Gemini free tier → Offline (BM25 + rule templates). Every gate is measured Offline, so results repeat exactly.
- **Nothing reaches Jira without the verifier**, and live filing happens only on an explicit click.

Docs: **[docs/USER_GUIDE.md](docs/USER_GUIDE.md) (how to use this project)** · [docs/DETAILED_DESIGN.md](docs/DETAILED_DESIGN.md) (code-level design + one-image diagram) · [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (Mermaid diagrams) · [docs/DESIGN.md](docs/DESIGN.md) (living design, with an implementation log) · [PROGRESS.md](PROGRESS.md) · [CLAUDE.md](CLAUDE.md) · original v3 in [docs/DESIGN_v3_original.md](docs/DESIGN_v3_original.md)

## Quick start
```bash
pip install -e ".[dev]"
make test       # 100+ unit tests incl. dashboard smoke test (offline)
make eval       # 60-case golden gates (offline); writes runs/eval_report.md
make demo       # Streamlit dashboard on http://localhost:8501
```
`make data` regenerates every data file deterministically; `make data-check` fails if anything would change.

## 5-minute demo script
1. **Run PR-102** (sidebar picker) and show *Home*: DiffRiskAgent cut 1,200 tests to **214** (82% box time saved). Open *Suite Diff* for the per-test reasons `D / H / E / C → R`.
2. Open *Agent Trace*: the stage table (contract per handoff), then the **frozen `FailureFacts`** (I3) parsed from the simulated PTA log.
3. Back on *Home*: LogTriageRCAAgent matched **WCONN-312 at 0.87 → DUPLICATE**, READY_FOR_FILING with a link, not a new ticket.
4. Switch to **PR-103**: top match WCONN-355 at **0.72 → AMBIGUOUS**; *Jira Review* shows the verifier's plain-English reason and a disabled "File to Jira" button.
5. Open *KPI Scorecard*: 5 gates over 60 labelled cases, including the two misses kept on purpose; the router trace shows the tier used per call.
6. Pick **PR-101** and click **File to Jira** on the approved ticket (mock outbox by default; Jira Cloud if configured below).

## Optional: live LLM tiers
Set keys in `.env` (copy `.env.example`) or your cloud environment. Model names are never hard-coded:
```bash
export OPENAI_API_KEY=...   # then:
python -m scripts.list_models          # shows models your key can use
export OPENAI_MODEL=<one of them>      # same for GEMINI_API_KEY / GEMINI_MODEL
LLM_MODE=live make demo                # make eval-live prints the tier used per call
```

## Optional: file to a real Jira Cloud demo site
1. Create a free Atlassian site and a project with key `WCONN` (its create screen needs a Priority field).
2. Create an API token in your Atlassian account settings.
3. `export JIRA_BASE_URL=https://<site>.atlassian.net JIRA_EMAIL=<you> JIRA_API_TOKEN=<token> JIRA_PROJECT_KEY=WCONN`
4. In *Jira Review* choose "Jira Cloud demo site" and click **File to Jira**. Duplicates are linked with the `Duplicate` link type.

## Deploy the interactive app (Streamlit Community Cloud)
Repository `sweetdsp/multiagenttestorchestrator_Wireless`, branch `main`, main file `app/Home.py`, Secrets `LLM_MODE = "offline"`. Keep public apps Offline (no API keys). Steps in [docs/USER_GUIDE.md](docs/USER_GUIDE.md) section 13.

## Deploy to Vercel (static dashboard)
`web/` is a static copy of the dashboard (Streamlit cannot run on Vercel). Import the repo in Vercel and set **Root Directory** to `web`. Details in [docs/USER_GUIDE.md](docs/USER_GUIDE.md) section 12.

## Layout
```
src/            schemas (I1-I6), config, orchestrator, llm_router, retrieval, evaluation, agents/, tools/, integrations/
data/           generated catalog, history, KB, Jira history, golden set (seeded, committed); log_formats.md
sample_prs/     PR-101 / PR-102 / PR-103 (change.diff + meta.json)
scripts/        deterministic data generators, list_models, eval_live
app/            Streamlit dashboard (Home + 4 pages)
web/            static dashboard for Vercel (index.html, data.json, vercel.json)
tests/          unit/ and eval/
```
