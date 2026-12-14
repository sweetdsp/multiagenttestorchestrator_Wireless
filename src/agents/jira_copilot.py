"""Agent 3: JiraCopilotAgent (author). Turns I4 + I3 into a structured DraftJiraTicket (I5).

Claims are always built by code from I3 / I4, so every claim a real draft carries is traceable. In Live mode the
LLM may rewrite only the summary and the repro steps; the verifier still audits the result.
"""

from __future__ import annotations

from pydantic import BaseModel

from src import config
from src.schemas import Claim, Classification, DraftJiraTicket, FailureFacts, RCATriageAssessment

AREA = {"BLE_ACL_LINK": "BLE/ACL", "BLE_GATT": "BLE/GATT", "BLE_SMP": "BLE/SMP", "COEX_PTA": "Coex/PTA", "BT_A2DP": "A2DP",
        "HCI_TRANSPORT": "HCI", "RF_PHY": "RF", "POWER_MGMT": "Power"}


class DraftOut(BaseModel):
    summary: str
    repro_steps: list[str]


def _g(x) -> str:
    return f"{x:g}" if isinstance(x, float) else str(x)


def build_claims(f: FailureFacts, a: RCATriageAssessment) -> list[Claim]:
    claims: list[Claim] = []
    if f.hci_status_code:
        claims.append(Claim(kind="hci_status", value=f.hci_status_code, text=f"HCI status {f.hci_status_code} ({f.hci_status_name})"))
    for field, unit in (("conn_interval_ms", "ms"), ("peripheral_latency", ""), ("supervision_timeout_ms", "ms"), ("rssi_dbm", "dBm"),
                        ("pta_denials_per_s", "denials/s"), ("retransmissions", ""), ("throughput_kbps", "kbps")):
        v = getattr(f, field)
        if v is not None:
            claims.append(Claim(kind="metric", field=field, value=_g(v), text=f"{field} = {_g(v)} {unit}".strip()))
    if f.assert_location:
        claims.append(Claim(kind="assert_location", value=f.assert_location, text=f"assert at {f.assert_location}"))
    for c in a.spec_citations:
        claims.append(Claim(kind="spec_quote", chunk_id=c.chunk_id, value=c.text, text=f"[{c.chunk_id}] {c.text}"))
    if a.classification == Classification.DUPLICATE and a.duplicate_candidates:
        d = a.duplicate_candidates[0]
        claims.append(Claim(kind="duplicate_ref", value=d.jira_id, text=f"duplicate of {d.jira_id} (similarity {d.similarity})"))
    return claims


def template_summary(f: FailureFacts) -> str:
    area = AREA.get(f.subsystem, f.subsystem)
    if f.assert_location:
        extra = " (null dereference)" if f.symptom and "null_deref" in f.symptom else ""
        task = f" in {f.crash_task}" if f.crash_task else ""
        return f"[{area}] Firmware assert at {f.assert_location}{extra}{task}"
    if f.hci_status_code:
        cond = []
        if f.supervision_timeout_ms is not None:
            at_min = f.supervision_timeout_ms <= config.SUPERVISION_TIMEOUT_SPEC_MIN_MS
            cond.append(f"LSTO at {_g(f.supervision_timeout_ms)} ms{' minimum' if at_min else ''}")
        if f.rssi_dbm is not None and f.rssi_dbm <= config.SIGNATURE_THRESHOLDS["low_rssi"]:
            cond.append(f"{f.rssi_dbm} dBm RSSI")
        if (f.pta_denials_per_s or 0) >= config.SIGNATURE_THRESHOLDS["pta_high"]:
            cond.append("PTA denial spike")
        tail = (": " + (" under ".join([cond[0], " and ".join(cond[1:])]) if len(cond) > 1 else cond[0])) if cond else ""
        return f"[{area}] {f.hci_status_code} {f.hci_status_name}{tail}"
    bits = []
    if f.symptom and "a2dp_glitch" in f.symptom:
        bits.append("A2DP glitch")
    if f.pta_denials_per_s:
        bits.append(f"{f.pta_denials_per_s} PTA denials/s")
    if f.throughput_kbps is not None:
        bits.append(f"throughput {f.throughput_kbps} kbps")
    return f"[{area}] " + (", ".join(bits) if bits else "Test failure")


def template_repro(f: FailureFacts) -> list[str]:
    steps = ["Build the firmware from the PR branch and flash the simulated testbed.", f"Run {f.test_id} ({f.subsystem}) on the bench."]
    if f.conn_interval_ms is not None:
        steps.append(f"Use connection interval {_g(f.conn_interval_ms)} ms, peripheral latency {f.peripheral_latency}, "
                     f"supervision timeout {_g(f.supervision_timeout_ms)} ms.")
    if f.rssi_dbm is not None:
        steps.append(f"Attenuate the link to about {f.rssi_dbm} dBm RSSI.")
    if f.pta_denials_per_s:
        steps.append(f"Generate Wi-Fi TX load until about {f.pta_denials_per_s} PTA denials per second are observed.")
    if f.assert_location:
        steps.append(f"Send the write that precedes the assert at {f.assert_location}.")
    steps.append(f"Observe the failure; raw log: {f.raw_log_path}.")
    return steps


def priority_of(f: FailureFacts) -> tuple[str, str]:
    if f.assert_location or f.hci_status_code in ("0x08", "0x3E", "0x3D"):
        return "P1-High", "Major"
    return "P2-Medium", "Minor"


def evidence_block(f: FailureFacts, a: RCATriageAssessment) -> str:
    lines = [f"Test: {f.test_id} ({f.subsystem})"]
    if f.hci_status_code:
        lines.append(f"HCI status: {f.hci_status_code} {f.hci_status_name}")
    for field in ("conn_interval_ms", "peripheral_latency", "supervision_timeout_ms", "rssi_dbm", "pta_denials_per_s",
                  "retransmissions", "throughput_kbps", "assert_location", "crash_task", "crash_pc"):
        v = getattr(f, field)
        if v is not None:
            lines.append(f"{field}: {_g(v)}")
    lines.append(f"Raw log: {f.raw_log_path} (lines {', '.join(map(str, f.log_line_refs))})")
    for c in a.spec_citations:
        lines.append(f'Spec [{c.chunk_id}]: "{c.text}"')
    if a.duplicate_candidates:
        d = a.duplicate_candidates[0]
        lines.append(f"Closest past ticket: {d.jira_id} (similarity {d.similarity}, {d.status})")
    lines.append(f"Hypothesis: {a.root_cause_hypothesis}")
    return "\n".join(lines)


class JiraCopilotAgent:
    name = "JiraCopilotAgent"

    def __init__(self, router=None):
        self.router = router

    def run(self, facts: FailureFacts, assessment: RCATriageAssessment) -> DraftJiraTicket:
        summary, steps = template_summary(facts), template_repro(facts)
        if self.router is not None:
            prompt = ("Draft a Jira bug. FACTS: "
                      + str({k: v for k, v in facts.model_dump().items() if v is not None and k != "log_line_refs"})
                      + f"\nHYPOTHESIS: {assessment.root_cause_hypothesis}\nWrite a one-line summary starting with [area] and 4-6 repro steps. "
                        "Use only the values above.")
            res = self.router.complete("jira_draft", prompt, DraftOut, offline=lambda: DraftOut(summary=summary, repro_steps=steps))
            summary, steps = res.value.summary, res.value.repro_steps
        prio, sev = priority_of(facts)
        linked = (assessment.duplicate_candidates[0].jira_id
                  if assessment.classification == Classification.DUPLICATE and assessment.duplicate_candidates else None)
        return DraftJiraTicket(summary=summary, priority=prio, severity=sev,
                               component=config.SUBSYSTEM_TO_COMPONENT.get(facts.subsystem, "FW-General"),
                               repro_steps=steps, evidence_block=evidence_block(facts, assessment), linked_issue_id=linked,
                               claims=build_claims(facts, assessment))
