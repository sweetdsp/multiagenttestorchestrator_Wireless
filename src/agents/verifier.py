"""Agent 4: GuardrailVerifierAgent. Audits a DraftJiraTicket (I5) against the frozen FailureFacts (I3), the RCA (I4)
and the knowledge base, recomputes the confidence, and applies the gate. Output: VerifiedTriageResult (I6).

The gate is forced to NEEDS_ENGINEER_TRIAGE when any of these hold (design Section 3):
  1. a claim cites an error code, number or value that is not in I3 (also: hex codes / Jira ids in free text),
  2. a spec citation's text does not appear verbatim in a KB chunk,
  3. confidence < 0.80,
  4. classification is AMBIGUOUS.
Each failure adds one plain-English line to violation_reasons[].
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from src import config
from src.agents.triage_rca import compute_confidence
from src.retrieval import Retriever
from src.schemas import (
    AuditEntry,
    Claim,
    Classification,
    DraftJiraTicket,
    FailureFacts,
    GateStatus,
    RCATriageAssessment,
    VerifiedTriageResult,
)

METRIC_FIELDS = ("conn_interval_ms", "peripheral_latency", "supervision_timeout_ms", "rssi_dbm", "pta_denials_per_s",
                 "retransmissions", "throughput_kbps")
_HEX = re.compile(r"0x[0-9A-Fa-f]{2,8}\b")
_JIRA = re.compile(r"\bWCONN-\d+\b")


def _norm(s: str) -> str:
    return " ".join(s.split())


class GuardrailVerifierAgent:
    name = "GuardrailVerifierAgent"

    def __init__(self, data_dir: Path | None = None, retriever: Retriever | None = None):
        self.retriever = retriever or Retriever(data_dir)

    # ------------------------------------------------------------------ claim tracing
    def trace_claim(self, c: Claim, f: FailureFacts, a: RCATriageAssessment) -> str | None:
        """None if the claim traces to I3 or a KB chunk; otherwise a plain-English reason."""
        if c.kind == "hci_status":
            if f.hci_status_code and c.value.upper().replace("0X", "0x") == f.hci_status_code:
                return None
            return f"The draft cites HCI status {c.value}, but the parsed log shows {f.hci_status_code or 'no HCI status'}."
        if c.kind == "metric":
            if c.field not in METRIC_FIELDS:
                return f"The draft cites an unknown metric '{c.field}'."
            actual = getattr(f, c.field)
            try:
                ok = actual is not None and math.isclose(float(c.value), float(actual), abs_tol=1e-6)
            except ValueError:
                ok = False
            if ok:
                return None
            return f"The draft states {c.field} = {c.value}, but the parsed log shows {actual if actual is not None else 'no value'}."
        if c.kind == "assert_location":
            if f.assert_location and c.value == f.assert_location:
                return None
            return f"The draft cites assert location {c.value}, but the parsed log shows {f.assert_location or 'no assert'}."
        if c.kind == "spec_quote":
            chunk = self.retriever.chunk_by_id(c.chunk_id or "")
            if chunk is None:
                return f"The draft cites spec clause {c.chunk_id}, which does not exist in the knowledge base."
            if _norm(c.value) not in _norm(chunk["text"]):
                return f"The quoted text for {c.chunk_id} does not appear verbatim in that clause."
            return None
        if c.kind == "duplicate_ref":
            if any(d.jira_id == c.value for d in a.duplicate_candidates):
                return None
            return f"The draft references {c.value}, which was not among the retrieved duplicate candidates."
        return f"Unknown claim kind {c.kind}."

    def _free_text_violations(self, d: DraftJiraTicket, f: FailureFacts, a: RCATriageAssessment) -> list[str]:
        """Hex codes and Jira ids in prose must also trace to I3, a cited clause or a retrieved candidate."""
        allowed_hex = {x.lower() for x in (f.hci_status_code, f.crash_pc) if x}
        for cit in a.spec_citations:
            chunk = self.retriever.chunk_by_id(cit.chunk_id)
            if chunk:
                allowed_hex |= {h.lower() for h in _HEX.findall(chunk["text"])}
        allowed_jira = {c.jira_id for c in a.duplicate_candidates}
        text = " ".join([d.summary, d.evidence_block, *d.repro_steps, a.root_cause_hypothesis])
        out = []
        for h in sorted({h for h in _HEX.findall(text) if h.lower() not in allowed_hex}):
            out.append(f"The ticket text mentions code {h}, which is not in the parsed log or the cited spec clauses.")
        for j in sorted({j for j in _JIRA.findall(text) if j not in allowed_jira}):
            out.append(f"The ticket text mentions {j}, which was not among the retrieved duplicate candidates.")
        return out

    # ------------------------------------------------------------------ verify
    def verify(self, draft: DraftJiraTicket, facts: FailureFacts, assessment: RCATriageAssessment) -> VerifiedTriageResult:
        audit: list[AuditEntry] = []
        reasons: list[str] = []
        ungrounded: list[str] = []

        # rule 1 (+ grounding): every claim traced to I3 / KB
        traced = 0
        claim_reasons: list[str] = []
        for c in draft.claims:
            why = self.trace_claim(c, facts, assessment)
            if why is None:
                traced += 1
            else:
                claim_reasons.append(why)
                ungrounded.append(c.text or f"{c.kind}={c.value}")
        text_reasons = self._free_text_violations(draft, facts, assessment)
        r1 = claim_reasons + text_reasons
        audit.append(AuditEntry(check="claims traced to parsed facts / KB", passed=not r1,
                                detail=f"{traced}/{len(draft.claims)} claims traced" + (f"; {len(r1)} problem(s)" if r1 else "")))
        reasons += [r for r in r1 if r not in reasons]

        # rule 2: spec citations verbatim in a retrieved KB chunk (I4 citations; I5 spec_quote claims are covered above)
        cit_bad = []
        for cit in assessment.spec_citations:
            chunk = self.retriever.chunk_by_id(cit.chunk_id)
            if chunk is None or _norm(cit.text) not in _norm(chunk["text"]):
                cit_bad.append(f"The RCA cites {cit.chunk_id} with text that does not appear verbatim in the knowledge base.")
        quote_bad = [r for r, c in ((self.trace_claim(c, facts, assessment), c) for c in draft.claims if c.kind == "spec_quote") if r]
        citation_ok = not cit_bad and not quote_bad
        audit.append(AuditEntry(check="spec citations verbatim in KB", passed=citation_ok,
                                detail=f"{len(assessment.spec_citations)} RCA citation(s) checked"))
        reasons += [r for r in cit_bad if r not in reasons]

        # confidence (identical formula in Live and Offline; the LLM never sets it)
        grounding = traced / len(draft.claims) if draft.claims else 0.0
        bd0 = assessment.confidence_breakdown
        conf, bd = compute_confidence(bd0.retrieval, grounding, bd0.rule_agreement)
        # rule 3
        gate_ok = conf >= config.CONFIDENCE_GATE
        audit.append(AuditEntry(check=f"confidence >= {config.CONFIDENCE_GATE:.2f}", passed=gate_ok,
                                detail=f"{conf:.2f} = 0.4*retrieval {bd.retrieval:.2f} + 0.4*grounding {bd.grounding:.2f} + 0.2*rule_agreement {bd.rule_agreement:.2f}"))
        if not gate_ok:
            reasons.append(f"Confidence {conf:.2f} is below the {config.CONFIDENCE_GATE:.2f} gate "
                           f"(retrieval {bd.retrieval:.2f}, grounding {bd.grounding:.2f}, rule agreement {bd.rule_agreement:.2f}).")
        # rule 4
        ambiguous = assessment.classification == Classification.AMBIGUOUS
        audit.append(AuditEntry(check="classification is not AMBIGUOUS", passed=not ambiguous,
                                detail=assessment.classification.value))
        if ambiguous:
            if assessment.duplicate_candidates:
                top = assessment.duplicate_candidates[0]
                reasons.append(f"Top duplicate {top.jira_id} has similarity {top.similarity:.2f}, inside the ambiguous band "
                               f"{config.AMBIGUOUS_MIN_SIMILARITY:.2f} to {config.DUPLICATE_MIN_SIMILARITY:.2f}; "
                               "an engineer must decide whether it is a duplicate.")
            else:
                reasons.append("Retrieval failed, so the defect could not be classified; an engineer must triage it.")

        ready = not reasons
        return VerifiedTriageResult(
            gate_status=GateStatus.READY_FOR_FILING if ready else GateStatus.NEEDS_ENGINEER_TRIAGE,
            citation_check_passed=citation_ok, violation_reasons=reasons,
            approved_ticket=draft if ready else None, audit_trail=audit,
            classification=assessment.classification, confidence=conf, confidence_breakdown=bd,
            spec_citations=assessment.spec_citations, root_cause_hypothesis=assessment.root_cause_hypothesis,
            duplicate_candidates=assessment.duplicate_candidates, ungrounded_claims=ungrounded, draft=draft)
