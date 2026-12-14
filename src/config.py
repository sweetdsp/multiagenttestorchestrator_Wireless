"""Single home for thresholds, weights, paths and environment-driven settings.

Nothing in the rest of the code base may hard-code a threshold or weight (CLAUDE.md hard rule).
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

# ----------------------------------------------------------------------------- paths
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("WQA_DATA_DIR", ROOT / "data"))
SAMPLE_PR_DIR = Path(os.environ.get("WQA_SAMPLE_PR_DIR", ROOT / "sample_prs"))
RUNS_DIR = Path(os.environ.get("WQA_RUNS_DIR", ROOT / "runs"))

# ----------------------------------------------------------------------------- determinism
SEED = 20261214
# "Today" for every recency calculation. Fixed so history, scores and evals never drift.
REFERENCE_DATE = date(2026, 12, 1)
HISTORY_RUNS = 30  # last-30-runs window for H(t); one run per day, run 1 = yesterday

# ----------------------------------------------------------------------------- risk scoring (design 4.1)
RISK_WEIGHTS = {"D": 0.45, "H": 0.25, "E": 0.15, "C": 0.15}
DEPENDENCY_SCORES = {"function": 1.0, "file": 0.6, "subsystem": 0.3, "none": 0.0}
RECENCY_SCORES = {"last_7_days": 1.0, "last_30_days": 0.5, "older": 0.0}
RECENCY_WINDOWS_DAYS = (7, 30)
SUBSYSTEM_CRITICALITY = {
    "COEX_PTA": 1.0,
    "BLE_ACL_LINK": 0.9,
    "BLE_GATT": 0.7,
}
DEFAULT_CRITICALITY = 0.5
LLM_ADJUSTMENT_MAX = 0.10
TIER_CRITICAL_MIN = 0.65  # R >= this: run on the PR
TIER_MEDIUM_MIN = 0.35  # R >= this (and below critical): defer to nightly gate
COMPLIANCE_FLOOR = 0.65  # mandatory_oem_compliance / escaped-defect tests: R = max(R, floor)

# ----------------------------------------------------------------------------- duplicate triage (design 4.2)
DUPLICATE_MIN_SIMILARITY = 0.85  # >= : DUPLICATE
AMBIGUOUS_MIN_SIMILARITY = 0.65  # [0.65, 0.85): AMBIGUOUS ; below: NEW_DEFECT
SIMILARITY_WEIGHTS = {"signature": 0.5, "text": 0.5}  # hybrid similarity, see retrieval.py
JIRA_SHORTLIST_K = 5

# ----------------------------------------------------------------------------- confidence (design 3)
CONFIDENCE_WEIGHTS = {"retrieval": 0.4, "grounding": 0.4, "rule_agreement": 0.2}
CONFIDENCE_GATE = 0.80
RULE_DISAGREEMENT_SCORE = 0.5
# retrieval = 1 - exp(-bm25_score / scale): maps a raw BM25 score to 0..1 deterministically.
BM25_NORMALISATION_SCALE = 14.0
KB_TOP_K = 3

# ----------------------------------------------------------------------------- LLM router (design 6.2 / token rules)
LLM_TIMEOUT_S = 15
GEMINI_MAX_RETRIES = 2
GEMINI_BACKOFF_S = 2.0
MAX_TOKENS = {"risk_review": 300, "rca": 600, "jira_draft": 500}


def llm_mode() -> str:
    """`offline` forces tier 3. Anything else enables the live tiers when keys exist."""
    return os.environ.get("LLM_MODE", "offline").strip().lower()


def openai_settings() -> dict[str, str]:
    return {"key": os.environ.get("OPENAI_API_KEY", ""), "model": os.environ.get("OPENAI_MODEL", "")}


def gemini_settings() -> dict[str, str]:
    return {"key": os.environ.get("GEMINI_API_KEY", ""), "model": os.environ.get("GEMINI_MODEL", "")}


def jira_settings() -> dict[str, str]:
    return {
        "base_url": os.environ.get("JIRA_BASE_URL", "").rstrip("/"),
        "email": os.environ.get("JIRA_EMAIL", ""),
        "token": os.environ.get("JIRA_API_TOKEN", ""),
        "project": os.environ.get("JIRA_PROJECT_KEY", "WCONN"),
        "issue_type": os.environ.get("JIRA_ISSUE_TYPE", "Bug"),
    }


def token_prices() -> tuple[float, float]:
    return (
        float(os.environ.get("LLM_PRICE_IN_PER_M", "0") or 0),
        float(os.environ.get("LLM_PRICE_OUT_PER_M", "0") or 0),
    )


# ----------------------------------------------------------------------------- jira mapping
PRIORITY_TO_JIRA = {"P0-Critical": "Highest", "P1-High": "High", "P2-Medium": "Medium", "P3-Low": "Low"}
SUBSYSTEM_TO_COMPONENT = {
    "BLE_ACL_LINK": "FW-BLE-Controller",
    "BLE_GATT": "FW-BLE-Host",
    "BLE_SMP": "FW-BLE-Host",
    "COEX_PTA": "FW-Coex",
    "BT_A2DP": "FW-BT-Classic",
    "HCI_TRANSPORT": "FW-HCI",
    "RF_PHY": "FW-RF",
    "POWER_MGMT": "FW-Power",
}

# ----------------------------------------------------------------------------- eval gates (design 5)
EVAL_GATES = {
    "selection_recall_min": 19,  # of 20
    "cycle_time_median_range": (0.75, 0.90),
    "fact_extraction_min": 15,  # of 15
    "duplicate_triage_min": 17,  # of 20, and no DUPLICATE labelled NEW
    "citation_adversarial_min": 5,  # of 5
}

# ----------------------------------------------------------------------------- log parsing (design 4.4)
PTA_FAILURE_DENIALS_PER_S = 10  # peak denials/s at or above this marks a coexistence failure
LARGE_WRITE_BYTES = 256  # crash-dump last ATT write at or above this tags the failure `large_write`
BENIGN_DISCONNECT_REASONS = ("0x00", "0x16")  # success / terminated by local host: not a failure
# symptom-tag thresholds used when building a failure signature (retrieval.py)
SIGNATURE_THRESHOLDS = {"pta_high": 10, "low_rssi": -80, "short_lsto_ms": 200, "min_interval_ms": 10.0,
                        "high_retx": 50, "throughput_drop_kbps": 500}

# Spec constant used by the offline RCA template (Core Spec Vol 4 Part E 7.8.12, see KB chunk core_v4_partE_7.8.12)
SUPERVISION_TIMEOUT_SPEC_MIN_MS = 100
