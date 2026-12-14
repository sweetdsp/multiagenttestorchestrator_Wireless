# User Guide: Wireless QA Intelligence Platform

This guide explains how to install, run, read and extend the project. For the architecture diagrams see [ARCHITECTURE.md](ARCHITECTURE.md); for design reasons see [DESIGN.md](DESIGN.md); for a short pitch and demo script see the [README](../README.md).

All data is synthetic and the specs are public. Nothing here talks to a real lab, and by default nothing calls an external API.

## 1. What it does

A pull request goes in; a triaged, verified Jira-ready defect comes out. The pipeline always runs in the same order:

| Stage | Component | Output (typed contract) |
| --- | --- | --- |
| 1 | `DiffRiskAgent` scores each of the 1,200 catalog tests from the diff and picks a subset | `SelectedTestPlan` |
| 2 | `WirelessSimRunner` simulates the selected tests and writes HCI / PTA-style logs | log files |
| 3 | `LogParsers` extract facts with regex and state machines (no LLM) | `FailureFacts` (frozen) |
| 4 | `LogTriageRCAAgent` retrieves similar Jira tickets and spec text, then classifies | `RCATriageAssessment` |
| 5 | `JiraCopilotAgent` drafts a ticket | `DraftJiraTicket` |
| 6 | `GuardrailVerifierAgent` checks every claim against facts and the spec KB | `VerifiedTriageResult` |

The input contract is `PRDiffPayload`. A ticket is filed only if the verifier gives `READY_FOR_FILING` and you click a button.

## 2. Install

Requirements: Python 3.11 or newer.

```bash
git clone https://github.com/sweetdsp/multiagenttestorchestrator_Wireless.git
cd multiagenttestorchestrator_Wireless
pip install -e ".[dev]"
```

## 3. Commands

| Command | What it does |
| --- | --- |
| `make demo` | Starts the Streamlit dashboard at http://localhost:8501 |
| `make test` | Runs the unit tests (offline) |
| `make eval` | Runs the 60-case golden gates and writes `runs/eval_report.md` |
| `make lint` | Runs `ruff` |
| `make web` / `make web-check` | Regenerates / checks the static dashboard data in `web/data.json` |
| `make data` | Regenerates every data file deterministically (fixed seeds) |
| `make data-check` | Fails if regenerating would change a committed file |
| `make ci` | lint, test, data-check, web-check, eval (what GitHub Actions runs) |
| `make eval-live` | Informational run through real LLMs; needs keys; never gates anything |

## 4. Use the dashboard

Start it with `make demo` and open http://localhost:8501. The sidebar has a "PR to analyse" picker (PR-101, PR-102, PR-103 and the evaluation PRs) and a "Re-run pipeline" button.

| Page | What to look at |
| --- | --- |
| **Home** | Tests selected out of the suite, box time saved, failures seen, then per-failure classification, confidence and gate status |
| **Agent Trace** | The stage table (one contract per handoff), the frozen `FailureFacts`, the LLM tier used per call |
| **Suite Diff** | Every test with its `D / H / E / C` inputs and final risk score `R`, and why it was selected or deferred |
| **Jira Review** | The draft ticket, the verifier's plain-English reason, duplicate links and the **File to Jira** button |
| **KPI Scorecard** | The 5 golden gates over 60 labelled cases, including the misses kept on purpose |

### The three sample PRs

| PR | Selected tests | Box time saved | Result | Gate |
| --- | --- | --- | --- | --- |
| PR-101 | 168 | about 85% | NEW_DEFECT (closest ticket WCONN-418 at 0.46) | READY_FOR_FILING |
| PR-102 | 214 | about 82% | DUPLICATE of WCONN-312 (0.87) | READY_FOR_FILING, linked to the existing ticket |
| PR-103 | 142 | about 88% | AMBIGUOUS (WCONN-355 at 0.72) | NEEDS_ENGINEER_TRIAGE, button disabled |

Try them in order: PR-102 shows duplicate detection, PR-103 shows the pipeline refusing to guess, PR-101 is the one to file.

## 5. How to read the results

- **Risk score** `R = 0.45·D + 0.25·H + 0.15·E + 0.15·C` (diff relevance, history, environment, compliance). Critical at 0.65 or more, Medium at 0.35 or more, otherwise Low. Compliance tests have a floor of 0.65. Only Critical tests run on the PR; the rest are deferred to nightly.
- **Duplicate similarity** is half Jaccard on signature tags and half TF-IDF cosine over a BM25 shortlist. 0.85 or more is DUPLICATE, 0.65 to under 0.85 is AMBIGUOUS, below 0.65 is NEW_DEFECT. This is always rule-based; an LLM can only affect `rule_agreement`.
- **Confidence** is `0.4·retrieval + 0.4·grounding + 0.2·rule_agreement`. The LLM never sets it. The gate is 0.80.
- **Gate status**: `READY_FOR_FILING` means every claim is grounded, confidence passes and the class is not AMBIGUOUS. `NEEDS_ENGINEER_TRIAGE` means a person must look: a claim was not grounded (for example a fabricated number or an altered spec quote), confidence is below the gate, or the class is AMBIGUOUS. The reasons are shown in *Jira Review*.
- **Spec citations** are verbatim sentences from the spec knowledge base in `data/bt_specs_kb/`. 23 of the 26 chunks were checked against the public Bluetooth Core Spec; 3 are marked `verified: false` (see DESIGN.md Section 12, O-1).

All thresholds and weights live in `src/config.py`, not in the code.

## 6. Run it from Python (no dashboard)

```python
from pathlib import Path
from src.orchestrator import PipelineOrchestrator

run = PipelineOrchestrator(runs_dir=Path("runs")).run_pr_dir(Path("sample_prs/PR-102"))
print(len(run.plan.selected_test_ids), f"{run.plan.box_hours_saved_pct:.1%}")
for o in run.outcomes:
    print(o.verified.classification.value, o.verified.gate_status.value)
```

Set `LLM_MODE=offline` (the default for tests) for repeatable results.

## 7. Bring your own PR

Create a folder with two files, then point the orchestrator at it (as above) or drop it under `sample_prs/` so the dashboard lists it:

```
my_pr/
  change.diff     # unified diff of the change
  meta.json       # pr_id, title, author_notes, diff_file, file, function, subsystem, fault, expected
```

Copy `sample_prs/PR-101/meta.json` as the starting point. The `fault` block says which simulated fault the change introduces, because the simulator needs a fault to produce a failing log. Look at a few folders under `data/eval_prs/` for variations.

## 8. Optional: live LLM tiers

By default everything runs Offline (BM25 plus rule templates). To use real models:

```bash
cp .env.example .env            # .env is git-ignored; never commit keys
export OPENAI_API_KEY=...
python -m scripts.list_models   # lists models your key can use
export OPENAI_MODEL=<one of them>
# optional second tier: GEMINI_API_KEY and GEMINI_MODEL
LLM_MODE=live make demo
```

The router tries OpenAI, then Gemini, then Offline. Model names are never hard-coded. Tests and the gating eval always force Offline. Live mode only changes wording and the LLM's opinion; the parsed facts, classification rules and confidence formula do not change.

## 9. Optional: file to a real Jira Cloud site

Filing uses the Mock adapter by default (it writes to a local outbox). For a real site:

1. Create a free Atlassian site with a project keyed `WCONN`.
2. Create an API token in your Atlassian account settings.
3. Set the variables:
   ```bash
   export JIRA_BASE_URL=https://<site>.atlassian.net JIRA_EMAIL=<you> JIRA_API_TOKEN=<token> JIRA_PROJECT_KEY=WCONN
   ```
4. In **Jira Review**, choose "Jira Cloud demo site" and click **File to Jira**.

Live filing never happens from tests or from a pipeline run, only from that click, and only for drafts the verifier approved.

## 10. Change things safely

- **Data files** under `data/` and `sample_prs/` are generated. Edit the scripts in `scripts/`, run `make data`, commit the result. `make data-check` guards against drift.
- **Spec text**: edit `scripts/kb_chunks.py`, then `make data` and `make ci`. The verifier quotes only from these chunks. Keep `chunk_id` values stable.
- **Thresholds or weights**: edit `src/config.py`, then update the matching number in DESIGN.md in the same commit.
- **Rules** (from `CLAUDE.md`): contract class names stay exactly as listed in Section 1; `FailureFacts` stays frozen; no real API calls in tests; fixed seeds; no secrets in git.

## 11. Troubleshooting

| Symptom | Fix |
| --- | --- |
| `make data-check` fails | Someone edited a generated file. Run `make data` and review the diff |
| `ModuleNotFoundError` | Run `pip install -e ".[dev]"` from the repo root |
| Dashboard shows no PRs | Run it from the repo root (`make demo`) so relative paths resolve |
| Live mode returns 401 | The API key is invalid or expired; the router then falls back to Offline |
| `make eval` fails a gate | Read `runs/eval_report.md`; the two designed misses (PR-E17, TRI-DUP-8) are expected and within the gate limits |

## 12. Deploy the dashboard to Vercel (static version)

Vercel cannot run Streamlit (it needs a long-running server with websockets), so the repo ships a static copy of the dashboard in `web/`: plain HTML and JavaScript that reads `web/data.json`, a snapshot of the Offline pipeline for all 20 PRs. It has the same five pages. **File to Jira** there is a mock; real filing and live LLM tiers need the Streamlit app.

Deploy steps in your Vercel account:

1. Import the GitHub repo as a new project.
2. Set **Root Directory** to `web`. This matters: the repo root has a `pyproject.toml`, which makes Vercel try to build a Python app and fail with `PYTHON_ENTRYPOINT_NOT_FOUND`.
3. Leave the framework preset as "Other" with no build or install command (`web/vercel.json` already says this). Deploy.

Preview locally with `cd web && python -m http.server 8000`.

If you change the pipeline, data or spec text, regenerate the snapshot and commit it:

```bash
make web        # rewrites web/data.json
make web-check  # fails if the committed snapshot is stale (part of make ci)
```

For the full interactive app (live LLM, real Jira), host Streamlit instead; see section 13.

## 13. Host the interactive app on Streamlit Community Cloud

The repo is ready for it: `requirements.txt` lists the runtime dependencies, `.streamlit/config.toml` sets headless mode, and the entrypoint is `app/Home.py`. A clean virtual environment built only from `requirements.txt` ran the app with no errors. The deploy itself needs your Streamlit account, so these steps are yours:

1. Sign in at https://share.streamlit.io with your GitHub account and allow access to `sweetdsp/multiagenttestorchestrator_Wireless` (it can be a private repo).
2. Click **Create app**, choose **Deploy a public app from GitHub**, then set:
   - Repository: `sweetdsp/multiagenttestorchestrator_Wireless`
   - Branch: `main`
   - Main file path: `app/Home.py`
3. Open **Advanced settings**, choose Python 3.11 or newer, and in **Secrets** paste `LLM_MODE = "offline"` (see `.streamlit/secrets.toml.example`). Deploy.
4. Optionally set a custom app URL, then open it and run PR-102 as in section 4.

Keep a public app Offline. Do not add `OPENAI_API_KEY`, `GEMINI_API_KEY` or Jira credentials to a public app's secrets, because anyone with the URL could spend the keys or click **File to Jira**. For live tiers or real filing, run it locally or make the app private (App settings, Sharing) and add the secrets there. Secrets are never committed (`.streamlit/secrets.toml` is git-ignored).

Community Cloud puts apps to sleep after inactivity and wakes them on the next visit; the first load takes a short while. The app writes run logs to a temporary folder, which resets on restart.
