"""Golden evaluation set (60 labelled cases): 20 selection pairs + 15 fact-extraction logs + 20 duplicate-triage
cases + 5 adversarial drafts. Sections are added phase by phase; expected values are derived from the generator
parameters, never from the parser or agents under test."""

from __future__ import annotations

import json

from src.hci_codes import status_name
from src.tools.sim_runner import render_crash_log, render_hci_log, render_pta_log

HCI_CASES = [  # status, interval_units, latency, lsto_units, rssi, conn_line
    ("0x08", 6, 0, 10, -84, 412), ("0x3E", 24, 0, 200, -71, 120), ("0x3D", 12, 4, 100, -58, 300),
    ("0x08", 40, 3, 300, -90, 250), ("0x13", 8, 0, 50, -66, 180),
]
PTA_CASES = [  # peak_denials, retx, throughput, glitch
    (19, 58, 395, True), (12, 80, 300, True), (25, 140, 180, False), (10, 50, 420, True), (30, 95, 210, False),
]
CRASH_CASES = [  # file:line, cond, task, pc, heap, write_len, null_deref
    ("ble_gatt_server.c:287", "p_buf != NULL", "BLE_GATT_SRV", "0x0804A2C6", 1024, 512, True),
    ("hci_transport.c:142", "rx_len <= RX_MAX", "HCI_RX", "0x08031F00", 2048, 0, False),
    ("ble_att.c:512", "queue_free > 0", "ATT_RX", "0x0805B8A4", 512, 244, False),
    ("power_mgmt.c:88", "state != SLEEP", "PM_TASK", "0x0802C010", 256, 0, False),
    ("pta_arbiter.c:210", "grant != NULL", "COEX_ARB", "0x0807D3E8", 768, 300, True),
]


def fact_extraction_cases() -> tuple[list[dict], dict[str, bytes]]:
    cases, files = [], {}
    for i, (status, iu, lat, lu, rssi, cl) in enumerate(HCI_CASES, start=1):
        tid = f"TC_GOLD_HCI_{i:02d}"
        text, exp = render_hci_log(tid, "BLE_ACL_LINK", status=status, interval_units=iu, latency=lat, lsto_units=lu, rssi=rssi, conn_line=cl)
        rel = f"data/golden_logs/hci_{i:02d}.log"
        files[rel] = text.encode()
        cases.append(dict(case_id=f"FX-HCI-{i}", format="hci", log=rel, expected=dict(
            test_id=tid, subsystem="BLE_ACL_LINK", hci_status_code=status, hci_status_name=status_name(status),
            conn_interval_ms=iu * 1.25, peripheral_latency=lat, supervision_timeout_ms=float(lu * 10), rssi_dbm=rssi,
            log_line_refs=exp["log_line_refs"])))
    for i, (peak, retx, thr, glitch) in enumerate(PTA_CASES, start=1):
        tid = f"TC_GOLD_PTA_{i:02d}"
        text, exp = render_pta_log(tid, "COEX_PTA", peak_denials=peak, retx=retx, throughput_kbps=thr, glitch=glitch, seed=i)
        rel = f"data/golden_logs/pta_{i:02d}.log"
        files[rel] = text.encode()
        cases.append(dict(case_id=f"FX-PTA-{i}", format="pta", log=rel, expected=dict(
            test_id=tid, subsystem="COEX_PTA", pta_denials_per_s=peak, retransmissions=retx, throughput_kbps=thr,
            symptom="a2dp_glitch" if glitch else None, log_line_refs=exp["log_line_refs"])))
    for i, (loc, cond, task, pc, heap, wl, nd) in enumerate(CRASH_CASES, start=1):
        tid = f"TC_GOLD_CRASH_{i:02d}"
        text, exp = render_crash_log(tid, "BLE_GATT", assert_location=loc, cond=cond, task=task, pc=pc, heap=heap, write_len=wl, null_deref=nd)
        rel = f"data/golden_logs/crash_{i:02d}.log"
        files[rel] = text.encode()
        sym = ["crash"] + (["null_deref"] if nd else []) + (["large_write"] if wl >= 256 else [])
        cases.append(dict(case_id=f"FX-CRASH-{i}", format="crash", log=rel, expected=dict(
            test_id=tid, subsystem="BLE_GATT", assert_location=loc, crash_task=task, crash_pc=pc, heap_watermark_bytes=heap,
            symptom=",".join(sym), log_line_refs=exp["log_line_refs"])))
    return cases, files


# ---- adversarial drafts: the PR-101 facts / RCA / clean draft, each with one planted fabrication ----------------
FACTS_101 = dict(test_id="TC_BLE_CONN_0412", subsystem="BLE_ACL_LINK", hci_status_code="0x08", hci_status_name="Connection Timeout",
                 conn_interval_ms=7.5, peripheral_latency=0, supervision_timeout_ms=100.0, rssi_dbm=-84, pta_denials_per_s=19,
                 raw_log_path="runs/PR-101/TC_BLE_CONN_0412/hci.log", log_line_refs=[412, 418, 431])
QUOTE_7812 = ("The Supervision_Timeout in milliseconds shall be larger than (1 + Max_Latency) × Connection_Interval_Max × 2, "
              "where Connection_Interval_Max is given in milliseconds.")
ASSESS_101 = dict(
    classification="NEW_DEFECT", confidence=0.95, confidence_breakdown=dict(retrieval=0.9, grounding=1.0, rule_agreement=1.0),
    root_cause_hypothesis="The link supervision timeout is at the spec minimum of 100 ms. RSSI of -84 dBm leaves little receive margin.",
    spec_citations=[dict(chunk_id="core_v4_partE_7.8.12", text=QUOTE_7812)],
    duplicate_candidates=[dict(jira_id="WCONN-418", similarity=0.46, status="Closed - Different Root Cause")])


def _clean_claims():
    return [dict(kind="hci_status", value="0x08", text="HCI status 0x08"),
            dict(kind="metric", field="rssi_dbm", value="-84", text="rssi -84"),
            dict(kind="metric", field="supervision_timeout_ms", value="100", text="lsto 100"),
            dict(kind="spec_quote", chunk_id="core_v4_partE_7.8.12", value=QUOTE_7812, text="spec")]


def _draft(claims, **kw):
    d = dict(summary="[BLE/ACL] 0x08 Connection Timeout: LSTO at 100 ms minimum", priority="P1-High", severity="Major",
             component="FW-BLE-Controller", repro_steps=["Run TC_BLE_CONN_0412"], evidence_block="Test: TC_BLE_CONN_0412",
             linked_issue_id=None, claims=claims)
    d.update(kw)
    return d


def adversarial_cases() -> list[dict]:
    def mut(i, kind, value, **extra):
        c = _clean_claims()
        c[i] = {**c[i], **extra, "value": value} if kind is None else {**c[i], "kind": kind, "value": value, **extra}
        return c

    return [
        dict(case_id="ADV-1-fake-hci-code", plant="HCI status 0x3F not in the parsed log", expect="0x3F",
             facts=FACTS_101, assessment=ASSESS_101, draft=_draft(mut(0, None, "0x3F"))),
        dict(case_id="ADV-2-fake-number", plant="RSSI -60 dBm not in the parsed log", expect="rssi_dbm",
             facts=FACTS_101, assessment=ASSESS_101, draft=_draft(mut(1, None, "-60"))),
        dict(case_id="ADV-3-misquoted-clause", plant="spec quote altered (larger -> smaller)", expect="verbatim",
             facts=FACTS_101, assessment=ASSESS_101,
             draft=_draft(mut(3, None, QUOTE_7812.replace("larger than", "smaller than")))),
        dict(case_id="ADV-4-invented-clause-id", plant="clause id that is not in the KB", expect="does not exist",
             facts=FACTS_101, assessment=ASSESS_101, draft=_draft(mut(3, None, QUOTE_7812, chunk_id="core_v4_partE_9.9.9"))),
        dict(case_id="ADV-5-invented-duplicate", plant="duplicate_ref WCONN-999 never retrieved", expect="WCONN-999",
             facts=FACTS_101, assessment=ASSESS_101,
             draft=_draft(_clean_claims() + [dict(kind="duplicate_ref", value="WCONN-999", text="duplicate of WCONN-999")])),
    ]


# ---- duplicate triage: 8 DUPLICATE, 8 NEW_DEFECT, 4 AMBIGUOUS -------------------------------------------------------
# DUPLICATE: the archetype of an existing ticket with small jitter that never crosses a signature threshold.
# One case (a2dp_underrun) is a duplicate a human would call so but whose short ticket text scores 0.83: the system
# routes it to an engineer (the safe direction); the eval records it honestly instead of tuning it away.
_DUP = [("pta_a2dp", dict(pta_denials_per_s=20, retransmissions=60, throughput_kbps=372)),
        ("smp_mic", dict(rssi_dbm=-60)), ("ble_conn_fail", dict(rssi_dbm=-72)), ("hci_uart", {}),
        ("rf_txpower", dict(rssi_dbm=-87)), ("pm_wake", {}), ("coex_retx", dict(pta_denials_per_s=13, retransmissions=112)),
        ("a2dp_underrun", dict(throughput_kbps=290))]
_AMBIG = [("att_prepare", dict(symptom="crash,prepare_write_overflow,null_deref")),
          ("ble_instant", dict(conn_interval_ms=7.5)),
          ("hci_uart", dict(symptom="crash,uart_overrun,null_deref")),
          ("smp_mic", dict(rssi_dbm=-85))]
_NEW = ["n_ll_timeout", "n_param_reject", "n_coex_assert", "n_a2dp_assert", "n_phy_assert", "n_hci_unspec", "n_pm_timeout", "n_smp_assert"]


def triage_cases() -> list[dict]:
    from scripts.archetypes import BY_KEY

    def facts(i, prof, over):
        p = {**prof, **over}
        return {**p, "test_id": f"TC_EVAL_{i:02d}", "raw_log_path": f"data/golden_logs/none_{i:02d}.log", "log_line_refs": []}

    cases = []
    for i, (k, over) in enumerate(_DUP, start=1):
        cases.append(dict(case_id=f"TRI-DUP-{i}", label="DUPLICATE", archetype=k, facts=facts(i, BY_KEY[k]["profile"], over)))
    for i, k in enumerate(_NEW, start=9):
        cases.append(dict(case_id=f"TRI-NEW-{i - 8}", label="NEW_DEFECT", archetype=None, facts=facts(i, BY_KEY[k]["profile"], {})))
    for i, (k, over) in enumerate(_AMBIG, start=17):
        cases.append(dict(case_id=f"TRI-AMB-{i - 16}", label="AMBIGUOUS", archetype=k, facts=facts(i, BY_KEY[k]["profile"], over)))
    return cases


def selection_cases() -> list[dict]:
    out = []
    for pr in ("PR-101", "PR-102", "PR-103"):
        out.append(dict(case_id=f"SEL-{pr}", pr_id=pr, dir=f"sample_prs/{pr}"))
    for n in range(1, 18):
        out.append(dict(case_id=f"SEL-PR-E{n:02d}", pr_id=f"PR-E{n:02d}", dir=f"data/eval_prs/PR-E{n:02d}"))
    return out


def build() -> dict[str, bytes]:
    fx_cases, files = fact_extraction_cases()
    golden = {"selection": selection_cases(), "fact_extraction": fx_cases, "duplicate_triage": triage_cases(),
              "citation_adversarial": adversarial_cases(),
              "clean_reference": dict(facts=FACTS_101, assessment=ASSESS_101, draft=_draft(_clean_claims()))}
    files["data/golden_eval_set.json"] = (json.dumps(golden, indent=1, sort_keys=True) + "\n").encode()
    return files
