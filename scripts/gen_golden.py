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


def build() -> dict[str, bytes]:
    fx_cases, files = fact_extraction_cases()
    golden = {"fact_extraction": fx_cases}
    files["data/golden_eval_set.json"] = (json.dumps(golden, indent=1, sort_keys=True) + "\n").encode()
    return files
