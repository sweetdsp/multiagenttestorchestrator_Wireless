"""Agent 2: LogTriageRCAAgent (RAG). FailureFacts (I3, frozen) -> RCATriageAssessment (I4).

Retrieves spec clauses (BM25 over the KB) and similar past Jiras, classifies NEW_DEFECT / DUPLICATE / AMBIGUOUS with
the deterministic Section 4.2 thresholds, and writes a cited RCA. The LLM (Live mode) may only rephrase the
hypothesis and give an opinion on the class; the final class always comes from the thresholds, and the LLM opinion only
feeds the `rule_agreement` term of the confidence. The LLM never sets confidence.
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel

from src import config
from src.retrieval import Retriever, classify_similarity, tokenize
from src.schemas import (
    Classification,
    ConfidenceBreakdown,
    DuplicateCandidate,
    FailureFacts,
    RCATriageAssessment,
    SpecCitation,
)

_SENT_SPLIT = re.compile(r"(?<=[.])\s+(?=[A-Z])")


class RCAOut(BaseModel):
    hypothesis: str
    classification: Classification


def best_sentence(text: str, query_tokens: set[str]) -> str:
    """The sentence of a KB chunk with the most query-token overlap, returned verbatim (substring of the chunk)."""
    sents = _SENT_SPLIT.split(text)
    return max(sents, key=lambda s: (len(set(tokenize(s.replace("_", " "))) & query_tokens), -len(s)))


def compute_confidence(retrieval: float, grounding: float, rule_agreement: float) -> tuple[float, ConfidenceBreakdown]:
    w = config.CONFIDENCE_WEIGHTS
    c = w["retrieval"] * retrieval + w["grounding"] * grounding + w["rule_agreement"] * rule_agreement
    bd = ConfidenceBreakdown(retrieval=round(retrieval, 4), grounding=round(grounding, 4), rule_agreement=round(rule_agreement, 4))
    return round(c, 4), bd


def _g(x: float) -> str:
    return f"{x:g}"


def template_clauses(f: FailureFacts, available: set[str]) -> list[tuple[str, str | None]]:
    """Offline RCA: (sentence, chunk_id) pairs. A clause that needs a spec chunk is emitted only if retrieval found it,
    so the offline text can never cite what was not retrieved."""
    out: list[tuple[str, str | None]] = []

    def add(sentence: str, chunk: str | None = None):
        if chunk is None or chunk in available:
            out.append((sentence, chunk))

    code_chunk = f"core_v1_partF_{f.hci_status_code}" if f.hci_status_code else None
    if f.hci_status_code and f.hci_status_name:
        add(f"The test ended with HCI status {f.hci_status_code} ({f.hci_status_name}).", code_chunk)
    if f.supervision_timeout_ms is not None and f.conn_interval_ms:
        at_min = f.supervision_timeout_ms <= config.SUPERVISION_TIMEOUT_SPEC_MIN_MS
        lead = ("The link supervision timeout is at the spec minimum of "
                f"{_g(config.SUPERVISION_TIMEOUT_SPEC_MIN_MS)} ms." if at_min else f"The link supervision timeout is {_g(f.supervision_timeout_ms)} ms.")
        add(lead, "core_v4_partE_7.8.12")
        budget = int(f.supervision_timeout_ms // f.conn_interval_ms)
        add(f"At a {_g(f.conn_interval_ms)} ms connection interval this tolerates only about {budget} consecutive missed connection events.",
            "core_v6_partB_4.5.2")
    if f.rssi_dbm is not None and f.rssi_dbm <= config.SIGNATURE_THRESHOLDS["low_rssi"]:
        add(f"RSSI of {f.rssi_dbm} dBm leaves little receive margin, so packets are missed.", "core_v6_partA_rf")
    if (f.pta_denials_per_s or 0) >= config.SIGNATURE_THRESHOLDS["pta_high"]:
        add(f"{f.pta_denials_per_s} PTA denials per second starve Bluetooth of connection events.", "coex_pta_overview")
    if f.symptom and "a2dp_glitch" in f.symptom:
        add("The A2DP stream glitched while Bluetooth requests were denied.", "a2dp_v1.3_sbc_streaming")
    if (f.retransmissions or 0) >= config.SIGNATURE_THRESHOLDS["high_retx"]:
        add(f"Retransmissions peaked at {f.retransmissions}, which cuts effective throughput.", "core_v2_partB_4.4")
    if f.assert_location:
        task = f" in task {f.crash_task}" if f.crash_task else ""
        add(f"Firmware asserted at {f.assert_location}{task}.")
        if f.symptom and "null_deref" in f.symptom:
            add("The crash dump shows a null pointer dereference.")
        if f.symptom and "large_write" in f.symptom:
            add("The last ATT operation was a large attribute write, so the server buffer must be sized for the full value.",
                "core_v3_partF_3.2.9")
    if not out:
        out.append(("The parsed facts do not match a known failure pattern; an engineer should review the raw log.", None))
    return out


class LogTriageRCAAgent:
    name = "LogTriageRCAAgent"

    def __init__(self, data_dir: Path | None = None, router=None, retriever: Retriever | None = None):
        self.router = router
        self.retriever = retriever or Retriever(data_dir)

    def run(self, facts: FailureFacts) -> RCATriageAssessment:
        fd = facts.model_dump()
        try:
            hits = self.retriever.search_kb(self.retriever.kb_query(fd), k=8)
            dups = self.retriever.search_jira(fd, k=3)
        except Exception:  # noqa: BLE001 - failure policy: retrieval failure => AMBIGUOUS, confidence 0
            return self._retrieval_failure()
        if not hits:
            return self._retrieval_failure()

        by_id = {h.chunk["chunk_id"]: h for h in hits}
        # the exact error-code clause is always in scope when it exists (deterministic anchor beside BM25)
        if facts.hci_status_code:
            anchor = self.retriever.chunk_by_id(f"core_v1_partF_{facts.hci_status_code}")
            if anchor and anchor["chunk_id"] not in by_id:
                from src.retrieval import KBHit

                by_id[anchor["chunk_id"]] = KBHit(anchor, 0.0, 0.0)
        clauses = template_clauses(facts, set(by_id))
        cited_ids: list[str] = []
        for _, cid in clauses:
            if cid and cid not in cited_ids:
                cited_ids.append(cid)
        # pick, per chunk, the sentence that best matches the clauses that cite it (always a verbatim substring)
        citations = []
        for cid in cited_ids:
            toks = set(tokenize(" ".join(s for s, c in clauses if c == cid).replace("_", " ")))
            citations.append(SpecCitation(chunk_id=cid, text=best_sentence(by_id[cid].chunk["text"], toks)))
        template_text = " ".join(s for s, _ in clauses)

        top = dups[0].similarity if dups else None
        rule_class = Classification(classify_similarity(top))
        dup_cands = [DuplicateCandidate(jira_id=h.ticket["jira_id"], similarity=round(h.similarity, 2), status=h.ticket["status"]) for h in dups]

        hypothesis, agent_class, tier = template_text, rule_class, "offline"
        if self.router is not None:
            res = self.router.complete("rca", self._prompt(fd, citations, dup_cands), RCAOut,
                                       offline=lambda: RCAOut(hypothesis=template_text, classification=rule_class))
            hypothesis, agent_class, tier = res.value.hypothesis, res.value.classification, res.tier

        retrieval = max((by_id[c].normalized for c in cited_ids), default=0.0)
        grounding = self._citation_grounding(citations)
        agreement = 1.0 if agent_class == rule_class else config.RULE_DISAGREEMENT_SCORE
        conf, bd = compute_confidence(retrieval, grounding, agreement)
        return RCATriageAssessment(classification=rule_class, root_cause_hypothesis=hypothesis, spec_citations=citations,
                                   duplicate_candidates=dup_cands, confidence=conf, confidence_breakdown=bd,
                                   agent_classification=agent_class, llm_tier=tier)

    # ------------------------------------------------------------------ internals
    def _citation_grounding(self, citations: list[SpecCitation]) -> float:
        """Preliminary grounding: share of citations that appear verbatim in their KB chunk. The verifier recomputes the
        final value over the I5 claims."""
        if not citations:
            return 0.0
        ok = 0
        for c in citations:
            chunk = self.retriever.chunk_by_id(c.chunk_id)
            if chunk and c.text in chunk["text"]:
                ok += 1
        return ok / len(citations)

    @staticmethod
    def _prompt(fd: dict, citations, dups) -> str:
        facts = {k: v for k, v in fd.items() if v is not None and k not in ("raw_log_path", "log_line_refs")}
        return ("FAILURE FACTS (immutable): " + str(facts) + "\nSPEC CLAUSES: "
                + " | ".join(f"[{c.chunk_id}] {c.text}" for c in citations)
                + "\nDUPLICATE CANDIDATES: " + "; ".join(f"{d.jira_id} sim={d.similarity} {d.status}" for d in dups)
                + "\nWrite a 2-4 sentence root-cause hypothesis using only the facts and clauses above, and your classification.")

    @staticmethod
    def _retrieval_failure() -> RCATriageAssessment:
        return RCATriageAssessment(
            classification=Classification.AMBIGUOUS, root_cause_hypothesis="Retrieval failed; no grounded hypothesis available.",
            confidence=0.0, confidence_breakdown=ConfidenceBreakdown(retrieval=0.0, grounding=0.0, rule_agreement=0.0))
