# Wireless QA Intelligence Platform — rules for Claude Code

Design source of truth: docs/DESIGN.md. If code and design disagree, stop and ask.
(docs/DESIGN_v3_original.md is the untouched v3 text as received; never edit it.)

## Every session
1. Read PROGRESS.md first. Work only on the phase marked NEXT.
2. Finish with: `make test` green, PROGRESS.md updated (done items, notes, next step), one PR.
3. Keep the session small. If the phase is too big, finish a coherent part, record exactly where you stopped in PROGRESS.md, and open the PR.
4. Keep docs/DESIGN.md in step with the code: every behaviour, number or name that changes in code is changed in the design doc in the same commit (see its "Implementation log" section).

## Hard rules
- Contract class names are exactly: PRDiffPayload, SelectedTestPlan, FailureFacts, RCATriageAssessment, DraftJiraTicket, VerifiedTriageResult.
- FailureFacts is frozen. No agent or LLM output may change its values.
- Tests and evals run with LLM_MODE=offline. Never call a real API in tests.
- Never commit secrets. Read keys only from environment variables.
- Thresholds and weights live in src/config.py, not inline.
- All generated data uses fixed seeds.
- Jira live filing happens only through an explicit UI click.

## Commands
- `make data` regenerate data/ and sample_prs/ (deterministic); `make data-check` verifies nothing drifts
- `make test` unit tests; `make eval` 60-case golden gates; `make lint`; `make demo` Streamlit app
