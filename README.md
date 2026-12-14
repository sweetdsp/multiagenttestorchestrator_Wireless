# Multi Agent Test Orchestrator — Wireless QA Intelligence Platform

Interview-ready showcase of AI-driven wireless (Bluetooth / Wi-Fi coexistence) QA, built on **public specs and synthetic data only**.
Four capabilities behind one dashboard: code-change-driven regression selection, simulated test execution,
RAG-assisted root-cause analysis, and gated Jira defect triage.

- Design (living document): [docs/DESIGN.md](docs/DESIGN.md) — original v3 text kept in [docs/DESIGN_v3_original.md](docs/DESIGN_v3_original.md)
- Build progress and handoff notes: [PROGRESS.md](PROGRESS.md)
- Rules for Claude Code sessions: [CLAUDE.md](CLAUDE.md)

## Quick start
```bash
pip install -e ".[dev]"
make test      # unit tests (offline)
make eval      # 60-case golden gates (offline)
make demo      # Streamlit dashboard
```
