"""Typed contracts I1-I6. Class names are canonical (design Section 3): code, UI, tests and docs use them verbatim.

I1 PRDiffPayload -> I2 SelectedTestPlan -> (sim + parsers) -> I3 FailureFacts (frozen)
   -> I4 RCATriageAssessment -> I5 DraftJiraTicket -> I6 VerifiedTriageResult
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ----------------------------------------------------------------------------- I1
class DiffHunk(_Model):
    file: str
    header: str = ""
    function: str | None = None  # enclosing function from the hunk header, if any
    added: list[str] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)


class PRDiffPayload(_Model):
    """I1: dashboard / CLI -> DiffRiskAgent. Empty or unparsable diff halts with a validation error."""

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


# ----------------------------------------------------------------------------- I2
class SelectedTestPlan(_Model):
    """I2: DiffRiskAgent -> WirelessSimRunner."""

    pr_id: str = ""
    selected_test_ids: list[str]
    deferred_test_ids: list[str]
    skipped_count: int = Field(ge=0)
    scores: dict[str, float]
    rationale: dict[str, str]
    est_box_hours_full: float = Field(ge=0)
    est_box_hours_selected: float = Field(ge=0)
    llm_mode_used: str
    tiers: dict[str, str] = Field(default_factory=dict)  # test_id -> critical|medium|low
    llm_adjustments: dict[str, float] = Field(default_factory=dict)
    changed_symbols: list[str] = Field(default_factory=list)

    @property
    def box_hours_saved_pct(self) -> float:
        if self.est_box_hours_full <= 0:
            return 0.0
        return 1.0 - self.est_box_hours_selected / self.est_box_hours_full


# ----------------------------------------------------------------------------- I3
class FailureFacts(_Model):
    """I3: LogParsers -> LogTriageRCAAgent. Frozen: nothing downstream may mutate parsed facts.

    Numeric fields are None when the log format that produced the failure does not carry them
    (e.g. a firmware crash dump has no connection interval).
    """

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
    # extras carried by the PTA / crash formats (all optional)
    crash_task: str | None = None
    crash_pc: str | None = None
    heap_watermark_bytes: int | None = None
    retransmissions: int | None = None
    throughput_kbps: int | None = None
    symptom: str | None = None  # short parser-derived tag, e.g. "a2dp_glitch"

    @field_validator("hci_status_code")
    @classmethod
    def _hex_code(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not (v.lower().startswith("0x") and len(v) == 4):
            raise ValueError("hci_status_code must look like 0x08")
        return "0x" + v[2:].upper()


# ----------------------------------------------------------------------------- I4
class Classification(str, Enum):
    NEW_DEFECT = "NEW_DEFECT"
    DUPLICATE = "DUPLICATE"
    AMBIGUOUS = "AMBIGUOUS"


class SpecCitation(_Model):
    chunk_id: str
    text: str


class DuplicateCandidate(_Model):
    jira_id: str
    similarity: float = Field(ge=0, le=1)
    status: str = ""


class ConfidenceBreakdown(_Model):
    retrieval: float = Field(ge=0, le=1)
    grounding: float = Field(ge=0, le=1)
    rule_agreement: float = Field(ge=0, le=1)


class RCATriageAssessment(_Model):
    """I4: LogTriageRCAAgent -> JiraCopilotAgent."""

    classification: Classification
    root_cause_hypothesis: str
    spec_citations: list[SpecCitation] = Field(default_factory=list)
    duplicate_candidates: list[DuplicateCandidate] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)
    confidence_breakdown: ConfidenceBreakdown
    agent_classification: Classification | None = None  # what the LLM/agent proposed, pre rule check
    llm_tier: str = "offline"


# ----------------------------------------------------------------------------- I5
ClaimKind = Literal["hci_status", "metric", "assert_location", "spec_quote", "duplicate_ref"]


class Claim(_Model):
    """One checkable statement in a draft. The verifier traces each claim to I3 or a KB chunk."""

    kind: ClaimKind
    value: str  # the code / number / quote / jira id being asserted
    field: str | None = None  # I3 field name for kind="metric"
    chunk_id: str | None = None  # KB chunk for kind="spec_quote"
    text: str = ""  # human-readable sentence


class DraftJiraTicket(_Model):
    """I5: JiraCopilotAgent -> GuardrailVerifierAgent. Never sent to Jira without passing I6."""

    summary: str
    priority: str
    severity: str
    component: str
    repro_steps: list[str]
    evidence_block: str
    linked_issue_id: str | None = None
    claims: list[Claim] = Field(default_factory=list)


# ----------------------------------------------------------------------------- I6
class GateStatus(str, Enum):
    READY_FOR_FILING = "READY_FOR_FILING"
    NEEDS_ENGINEER_TRIAGE = "NEEDS_ENGINEER_TRIAGE"


class AuditEntry(_Model):
    check: str
    passed: bool
    detail: str = ""


class VerifiedTriageResult(_Model):
    """I6: GuardrailVerifierAgent -> dashboard / Jira adapter. Any violation forces NEEDS_ENGINEER_TRIAGE."""

    gate_status: GateStatus
    citation_check_passed: bool
    violation_reasons: list[str] = Field(default_factory=list)
    approved_ticket: DraftJiraTicket | None = None
    audit_trail: list[AuditEntry] = Field(default_factory=list)
    # content audited (the example in design Section 3 shows I6 carrying these)
    classification: Classification
    confidence: float = Field(ge=0, le=1)
    confidence_breakdown: ConfidenceBreakdown
    spec_citations: list[SpecCitation] = Field(default_factory=list)
    root_cause_hypothesis: str = ""
    duplicate_candidates: list[DuplicateCandidate] = Field(default_factory=list)
    ungrounded_claims: list[str] = Field(default_factory=list)
    draft: DraftJiraTicket | None = None  # kept so the UI can show a blocked draft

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
