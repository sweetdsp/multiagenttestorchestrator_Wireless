# PROGRESS

All phases of design Section 8.3 are implemented. `make ci` (lint, unit tests, data-check, 60-case eval) is green.

- [x] Phase 0 — repo skeleton, CI
- [x] Phase 1 — schemas.py (I1–I6) and config.py
- [x] Phase 2 — data generators (exact 168 / 214 / 142 selected for PR-101/102/103)
- [x] Phase 3 — DiffRiskAgent
- [x] Phase 4 — WirelessSimRunner + LogParsers (15 / 15 golden logs exact)
- [x] Phase 5 — BM25 retrieval + DualModeLLMRouter
- [x] Phase 6 — LogTriageRCAAgent + JiraCopilotAgent
- [x] Phase 7 — GuardrailVerifierAgent + PipelineOrchestrator (5 / 5 adversarial drafts blocked)
- [x] Phase 8 — 60-case golden set + eval harness (all five gates met)
- [x] Phase 9 — Streamlit dashboard (smoke test loads every page)
- [x] Phase 10 — Jira adapters (mocked HTTP test) + 5-minute demo script in README

## Handoff notes
- The design doc is `docs/DESIGN.md`; Section 11 is the implementation log, Section 12 the open items. `docs/DESIGN_v3_original.md` is the untouched v3.
- Everything under `data/` and `sample_prs/` is generated: edit `scripts/`, run `make data`, commit the result. `make data-check` guards drift.
- Measured results: selection 19 / 20 (one designed miss), median box time saved 83.8%, fact extraction 15 / 15, duplicate triage 19 / 20 (0 DUPLICATE labelled NEW), citation grounding 5 / 5 with 0 ungrounded claims in any READY draft.

- Spec KB verified against the public Core Spec HTML on bluetooth.com. Unverified: `core_v6_partA_rf`, `coex_pta_overview`, `a2dp_v1.3_sbc_streaming`. `chunk_id` is a stable key; `section` in each chunk is the real location.

- Static Vercel dashboard in `web/` (`make web`, `make web-check`); deploy with Root Directory `web`.
- Architecture diagrams (Mermaid): `docs/ARCHITECTURE.md`.
- Code-level design with snippets: `docs/DETAILED_DESIGN.md`; one-image diagram `docs/diagrams/system-architecture.{svg,png}`.
- User guide: `docs/USER_GUIDE.md` (install, commands, dashboard, own PRs, live LLM and Jira).

## Open questions
See Section 12 of docs/DESIGN.md: O-1 (KB spec text: 23 of 26 chunks verified, 3 left unverified; see design Section 11 "KB verification"), O-2 live model names / expired OpenAI key, O-3 first real Jira filing, O-4 review Live-mode prompts with working keys, O-5 optional hosting (repo ready; owner deploys on Streamlit Community Cloud, USER_GUIDE section 13).
