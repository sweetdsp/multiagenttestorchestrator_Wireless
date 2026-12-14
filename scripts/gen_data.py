"""Phase 2 generator: catalog, history, dependency map, KB, Jira history, sample + eval PRs.

Everything is seeded; `build()` returns {relative_path: bytes}. The 3 named PRs are *calibrated* against the real
DiffRiskAgent scoring core so the selected counts are exactly 168 / 214 / 142 (design 4.3)."""

from __future__ import annotations

import json
import random
import sqlite3
import tempfile
from datetime import timedelta
from pathlib import Path

from scripts.archetypes import ARCHETYPES
from scripts.kb_chunks import CHUNKS
from src import config
from src.agents.diff_risk import compute_scores, tier_of
from src.data_access import DependencyMap, TestCase

SUBSYSTEMS = [  # name, count, id prefix
    ("COEX_PTA", 220, "TC_COEX_PTA"),
    ("BLE_ACL_LINK", 260, "TC_BLE_CONN"),
    ("BLE_GATT", 180, "TC_BLE_GATT"),
    ("BLE_SMP", 120, "TC_BLE_SMP"),
    ("BT_A2DP", 140, "TC_BT_A2DP"),
    ("HCI_TRANSPORT", 100, "TC_HCI_TRN"),
    ("RF_PHY", 100, "TC_RF_PHY"),
    ("POWER_MGMT", 80, "TC_PWR"),
]
assert sum(c for _, c, _ in SUBSYSTEMS) == 1200

TITLES = {
    "COEX_PTA": ["BT {a} under Wi-Fi {b} load, PTA grant latency", "PTA priority arbitration, {a} vs Wi-Fi {b}",
                 "2.4 GHz duty-cycle sharing with {a} active", "SCO retransmission under Wi-Fi {b}"],
    "BLE_ACL_LINK": ["LE connection at {a} interval, latency {n}", "Supervision timeout {b} at {a} interval",
                     "LE connection update from {a} interval", "Link loss detection with peer latency {n}"],
    "BLE_GATT": ["GATT write of {a}-byte value", "ATT MTU exchange then {a}-byte notify", "Prepare/execute write queue of {n} requests",
                 "GATT service discovery with {n} services"],
    "BLE_SMP": ["Pairing {b} with {a} IO capability", "Re-pair after bond deletion ({a})", "Key distribution {b}, {n} keys"],
    "BT_A2DP": ["A2DP SBC stream at {a} kbps", "A2DP start/suspend cycling x{n}", "A2DP with AVRCP volume ramp, {b}"],
    "HCI_TRANSPORT": ["HCI UART at {a} baud, burst of {n} ACL packets", "HCI flow control with {n} credits", "HCI reset and re-sync, {b}"],
    "RF_PHY": ["TX power sweep at {a} dBm", "RX sensitivity at {a} dBm, channel {n}", "PLL lock time at {b} temperature"],
    "POWER_MGMT": ["Deep sleep entry/exit x{n}", "Wake-up on connection event, sleep clock {a} ppm", "Idle current in state {b}"],
}
WORDS_A = ["7.5 ms", "15 ms", "30 ms", "45 ms", "100 ms", "512", "244", "185", "128", "-20", "-8", "0", "4", "250", "50", "115200", "921600"]
WORDS_B = ["light", "heavy", "bursty", "sustained", "marginal", "nominal", "cold", "hot", "legacy", "secure connections", "just works"]

REF = config.REFERENCE_DATE


# ----------------------------------------------------------------------------------------- catalog
def make_catalog(rng: random.Random) -> list[dict]:
    labels = [name for name, count, _ in SUBSYSTEMS for _ in range(count)]
    rng.shuffle(labels)
    # pin TC_BLE_CONN_0412 (design example) to a BLE_ACL_LINK test
    if labels[411] != "BLE_ACL_LINK":
        j = next(i for i, s in enumerate(labels) if s == "BLE_ACL_LINK" and i != 411)
        labels[411], labels[j] = labels[j], labels[411]
    prefix = {n: p for n, _, p in SUBSYSTEMS}
    tests = []
    for i, sub in enumerate(labels, start=1):
        title = rng.choice(TITLES[sub]).format(a=rng.choice(WORDS_A), b=rng.choice(WORDS_B), n=rng.choice([2, 3, 4, 8, 16, 32]))
        dur = rng.randint(12, 48)
        tests.append(dict(test_id=f"{prefix[sub]}_{i:04d}", title=title, subsystem=sub, duration_min=dur,
                          mandatory_oem_compliance=False, escaped_defect_id=None, tags=[sub.lower()]))
    # compliance floor population: 36 mandatory OEM tests + 10 linked to escaped field defects
    idx = list(range(len(tests)))
    rng.shuffle(idx)
    for i in idx[:36]:
        tests[i]["mandatory_oem_compliance"] = True
        tests[i]["tags"].append("mandatory_oem_compliance")
    for n, i in enumerate(idx[36:46]):
        tests[i]["escaped_defect_id"] = f"FIELD-{100 + n}"
        tests[i]["tags"].append("escaped_field_defect")
    return tests


# ----------------------------------------------------------------------------------------- history
def make_history(rng: random.Random, tests: list[dict]) -> dict[str, list[int]]:
    days: dict[str, list[int]] = {}
    for t in tests:
        if rng.random() < 0.12:
            days[t["test_id"]] = sorted(rng.sample(range(1, config.HISTORY_RUNS + 1), rng.randint(1, 5)))
        else:
            days[t["test_id"]] = []
    return days


def ensure_hot(rng: random.Random, days: dict[str, list[int]], tid: str) -> None:
    d = days[tid]
    if d and min(d) <= config.RECENCY_WINDOWS_DAYS[0]:
        return
    free = [i for i in range(1, config.RECENCY_WINDOWS_DAYS[0] + 1) if i not in d]
    d.append(rng.choice(free))
    d.sort()


# ----------------------------------------------------------------------------------------- scenarios
SCENARIOS = [
    # id, title, file, function, subsystem, secondary subsystems, fault kind, fault params, target
    dict(pr_id="PR-101", title="BLE supervision timeout tweak", file="hci_acl.c", function="hci_acl_default_conn_params",
         sub="BLE_ACL_LINK", secondary=["BLE_GATT", "BLE_SMP", "HCI_TRANSPORT"], target=168, fault_test="TC_BLE_CONN_0412",
         fault=dict(kind="hci_timeout", status="0x08", interval_units=6, latency=0, lsto_units=10, rssi=-84, pta_denials=19),
         expected=dict(classification="NEW_DEFECT", gate="READY_FOR_FILING")),
    dict(pr_id="PR-102", title="BT/Wi-Fi PTA priority change", file="pta_arbiter.c", function="pta_set_wifi_grant_window",
         sub="COEX_PTA", secondary=["BT_A2DP", "RF_PHY", "BLE_ACL_LINK"], target=214, fault_test=None,
         fault=dict(kind="pta_glitch", pta_denials=19, retx=58, throughput_kbps=395, symptoms=["a2dp_glitch", "high_retx", "throughput_drop"]),
         expected=dict(classification="DUPLICATE", gate="READY_FOR_FILING", duplicate_of="WCONN-312")),
    dict(pr_id="PR-103", title="GATT MTU buffer refactor", file="ble_gatt_server.c", function="gatt_alloc_att_buffer",
         sub="BLE_GATT", secondary=["BLE_SMP", "HCI_TRANSPORT", "BLE_ACL_LINK"], target=142, fault_test=None,
         fault=dict(kind="gatt_assert", assert_location="ble_gatt_server.c:287", task="BLE_GATT_SRV", pc="0x0804A2C6",
                    heap_watermark=1024, write_len=512, symptoms=["crash", "null_deref", "large_write"]),
         expected=dict(classification="AMBIGUOUS", gate="NEEDS_ENGINEER_TRIAGE", top_match="WCONN-355")),
]
# 17 additional PR + injected-fault pairs for the golden selection / cycle-time gates
_EXTRA = [
    ("ble_ll_conn.c", "ble_ll_conn_param_update", "BLE_ACL_LINK", "hci_timeout"),
    ("ble_ll_sched.c", "ll_sched_next_event", "BLE_ACL_LINK", "hci_timeout"),
    ("pta_arbiter.c", "pta_priority_table_load", "COEX_PTA", "pta_glitch"),
    ("coex_policy.c", "coex_apply_duty_cycle", "COEX_PTA", "pta_glitch"),
    ("ble_gatt_server.c", "gatt_handle_write_req", "BLE_GATT", "gatt_assert"),
    ("ble_att.c", "att_queue_prepare_write", "BLE_GATT", "gatt_assert"),
    ("ble_smp.c", "smp_pairing_confirm", "BLE_SMP", "smp_mic"),
    ("a2dp_source.c", "a2dp_pace_frames", "BT_A2DP", "pta_glitch"),
    ("hci_transport.c", "hci_uart_rx_isr", "HCI_TRANSPORT", "conn_failed"),
    ("rf_phy.c", "phy_set_tx_power", "RF_PHY", "hci_timeout"),
    ("power_mgmt.c", "pm_enter_deep_sleep", "POWER_MGMT", "conn_failed"),
    ("ble_ll_conn.c", "ble_ll_conn_create", "BLE_ACL_LINK", "conn_failed"),
    ("pta_arbiter.c", "pta_arbitrate_request", "COEX_PTA", "hci_timeout"),
    ("ble_gatt_server.c", "gatt_notify_enqueue", "BLE_GATT", "gatt_assert"),
    ("hci_acl.c", "hci_acl_tx_credit_return", "BLE_ACL_LINK", "hci_timeout"),
    ("coex_policy.c", "coex_scan_window_adjust", "COEX_PTA", "pta_glitch"),
    ("rf_phy.c", "phy_calibrate_temperature", "RF_PHY", "hci_timeout"),  # designed miss: stale dependency map
]
_SECONDARY = {"BLE_ACL_LINK": ["BLE_GATT", "HCI_TRANSPORT"], "COEX_PTA": ["BT_A2DP", "RF_PHY"], "BLE_GATT": ["BLE_SMP", "BLE_ACL_LINK"],
              "BLE_SMP": ["BLE_GATT", "BLE_ACL_LINK"], "BT_A2DP": ["COEX_PTA", "RF_PHY"], "HCI_TRANSPORT": ["BLE_ACL_LINK", "BLE_GATT"],
              "RF_PHY": ["COEX_PTA", "POWER_MGMT"], "POWER_MGMT": ["RF_PHY", "HCI_TRANSPORT"]}


def _fault_params(kind: str, rng: random.Random) -> dict:
    if kind == "hci_timeout":
        return dict(kind=kind, status="0x08", interval_units=rng.choice([6, 12, 24, 40]), latency=rng.choice([0, 0, 1, 2]),
                    lsto_units=rng.choice([10, 20, 30]), rssi=rng.randint(-92, -78), pta_denials=rng.randint(4, 24))
    if kind == "conn_failed":
        return dict(kind=kind, status="0x3E", interval_units=rng.choice([6, 12, 24]), latency=0, lsto_units=rng.choice([20, 100, 200]),
                    rssi=rng.randint(-85, -60), pta_denials=rng.randint(0, 12))
    if kind == "smp_mic":
        return dict(kind=kind, status="0x3D", interval_units=rng.choice([12, 24, 40]), latency=0, lsto_units=200, rssi=rng.randint(-70, -50), pta_denials=0)
    if kind == "pta_glitch":
        return dict(kind=kind, pta_denials=rng.randint(12, 30), retx=rng.randint(50, 140), throughput_kbps=rng.randint(180, 420),
                    symptoms=["a2dp_glitch", "high_retx", "throughput_drop"])
    if kind == "gatt_assert":
        f = rng.choice(["ble_gatt_server.c", "ble_att.c"])
        return dict(kind=kind, assert_location=f"{f}:{rng.randint(100, 900)}", task=rng.choice(["BLE_GATT_SRV", "ATT_RX"]),
                    pc=f"0x08{rng.randint(0x040000, 0x05FFFF):06X}", heap_watermark=rng.choice([512, 1024, 2048]),
                    write_len=rng.choice([244, 512]), symptoms=["crash", "null_deref"])
    raise ValueError(kind)


def _pr_scenarios(rng: random.Random) -> list[dict]:
    sc = [dict(s) for s in SCENARIOS]
    for n, (file, func, sub, kind) in enumerate(_EXTRA, start=1):
        sc.append(dict(pr_id=f"PR-E{n:02d}", title=f"{func} change in {file}", file=file, function=func, sub=sub,
                       secondary=_SECONDARY[sub], target=None, fault_test=None, fault=_fault_params(kind, rng),
                       expected={}, miss=(n == 17), size=rng.randint(115, 215)))
    return sc


# ----------------------------------------------------------------------------------------- calibration
def _candidates(tests: list[dict], sc: dict, rng: random.Random) -> list[str]:
    order = {s: i for i, s in enumerate([sc["sub"]] + sc["secondary"])}
    pool = [t for t in tests if t["subsystem"] in order]
    rng.shuffle(pool)
    pool.sort(key=lambda t: order[t["subsystem"]])
    return [t["test_id"] for t in pool]


def _to_cases(tests: list[dict]) -> list[TestCase]:
    return [TestCase(t["test_id"], t["title"], t["subsystem"], t["duration_min"], t["mandatory_oem_compliance"],
                     t["escaped_defect_id"], tuple(t["tags"])) for t in tests]


def _count_critical(cases, dep: DependencyMap, days, sc) -> int:
    parts = compute_scores(cases, dep, days, [sc["file"]], [sc["function"]])
    return sum(1 for p in parts.values() if tier_of(p.r) == "critical")


def _build_dep_entry(sc, cov: list[str], tests: list[dict], rng: random.Random, include_symbol=True):
    by_sub = [t["test_id"] for t in tests if t["subsystem"] == sc["sub"]]
    extra = rng.sample(by_sub, 40)
    file_tests = sorted(set(extra) | set(cov))
    sym = {"file": sc["file"], "subsystem": sc["sub"], "tests": sorted(cov)}
    return sym if include_symbol else None, {"subsystem": sc["sub"], "tests": file_tests}


def calibrate(tests, days, scenarios, seed) -> tuple[DependencyMap, dict[str, str]]:
    """Plant history + coverage so each named PR selects exactly `target` tests. Returns the dep map and the
    fault-test id per PR."""
    cases = _to_cases(tests)
    dep = DependencyMap()
    fault_tests: dict[str, str] = {}
    by_id = {t["test_id"]: t for t in tests}
    named = [s for s in scenarios if s["target"]]
    # the designed-miss PR needs a fault test no other PR may ever make "hot"
    miss_sc = next(s for s in scenarios if s.get("miss"))
    protected = next(t["test_id"] for t in tests if t["subsystem"] == miss_sc["sub"] and not days[t["test_id"]]
                     and not t["mandatory_oem_compliance"] and t["escaped_defect_id"] is None)
    ordered = [s for s in scenarios if not s["target"]] + named
    for _ in range(3):  # re-verify loop: later planting can in theory disturb earlier PRs
        for sc in ordered:
            rng = random.Random(f"{seed}-{sc['pr_id']}")
            cand = [t for t in _candidates(tests, sc, rng) if t != protected]
            ft = sc["fault_test"]
            if sc.get("miss"):
                ft = protected
                cov = cand[: sc["size"]]
                for t in cov:
                    ensure_hot(rng, days, t)
                sym, fil = _build_dep_entry(sc, cov, tests, rng, include_symbol=False)
                fil["tests"] = sorted(set(fil["tests"]) | {ft})  # file-level only: stale function map
                dep.files[sc["file"]] = fil
                fault_tests[sc["pr_id"]] = ft
                continue
            if ft is None:
                ft = next(t for t in cand if by_id[t]["subsystem"] == sc["sub"] and not by_id[t]["mandatory_oem_compliance"])
            cand = [ft] + [t for t in cand if t != ft]
            fault_tests[sc["pr_id"]] = ft
            hot_n = min(len(cand), (sc["target"] + 70) if sc["target"] else sc["size"])
            for t in cand[:hot_n]:
                ensure_hot(rng, days, t)
            if not sc["target"]:
                cov = cand[: sc["size"]]
            else:
                cov = None
                for k in range(1, len(cand) + 1):
                    sym, fil = _build_dep_entry(sc, cand[:k], tests, random.Random(f"{seed}-{sc['pr_id']}-file"))
                    trial = DependencyMap(symbols={sc["function"]: sym}, files={sc["file"]: fil})
                    if _count_critical(cases, trial, days, sc) == sc["target"]:
                        cov = cand[:k]
                        break
                if cov is None:
                    raise RuntimeError(f"could not calibrate {sc['pr_id']} to {sc['target']}")
            sym, fil = _build_dep_entry(sc, cov, tests, random.Random(f"{seed}-{sc['pr_id']}-file"))
            dep.symbols[sc["function"]] = sym
            dep.files[sc["file"]] = fil
        if all(_count_critical(cases, dep, days, s) == s["target"] for s in named):
            break
    else:
        raise RuntimeError("named PR counts unstable")
    return dep, fault_tests


# ----------------------------------------------------------------------------------------- diffs
def _diff_for(sc: dict) -> str:
    f, fn = sc["file"], sc["function"]
    pr = sc["pr_id"]
    if pr == "PR-101":
        body = ("@@ -88,9 +88,9 @@ void hci_acl_default_conn_params(struct conn_params *p)\n {\n"
                "     p->interval_min        = CONN_INTERVAL_7_5_MS;\n     p->interval_max        = CONN_INTERVAL_7_5_MS;\n"
                "     p->peripheral_latency  = 0;\n"
                "-    p->supervision_timeout = 200;   /* 2000 ms, units of 10 ms */\n"
                "+    p->supervision_timeout = 10;    /* 100 ms: tighten link-loss detection */\n }\n")
    elif pr == "PR-102":
        body = ("@@ -141,10 +141,10 @@ void pta_set_wifi_grant_window(struct pta_ctx *c, uint32_t bt_prio)\n {\n"
                "     c->bt_priority = bt_prio;\n"
                "-    c->wifi_tx_grant_us = 1500;\n"
                "-    c->bt_preempt_wifi  = true;\n"
                "+    c->wifi_tx_grant_us = 4500;   /* give Wi-Fi TX a longer uninterrupted window */\n"
                "+    c->bt_preempt_wifi  = false;\n"
                "     pta_commit(c);\n }\n")
    elif pr == "PR-103":
        body = ("@@ -270,13 +270,12 @@ uint8_t *gatt_alloc_att_buffer(struct gatt_srv *s, uint16_t mtu)\n {\n"
                "-    uint8_t *buf = pool_alloc(&s->att_pool, mtu);\n"
                "-    if (buf == NULL) {\n"
                "-        return NULL;\n"
                "-    }\n"
                "+    /* refactor: size from negotiated MTU, one shared path */\n"
                "+    uint8_t *buf = pool_alloc(&s->att_pool, s->att_mtu);\n"
                "     memset(buf, 0, mtu);\n"
                "     return buf;\n }\n")
    else:
        body = (f"@@ -{40 + len(fn)},8 +{40 + len(fn)},8 @@ int {fn}(struct ctx *c)\n {{\n"
                f"     c->state = ST_RUN;\n-    c->limit = LIMIT_OLD;\n+    c->limit = LIMIT_NEW;  /* {sc['title']} */\n"
                f"     return commit(c);\n }}\n")
    return f"diff --git a/{f} b/{f}\n--- a/{f}\n+++ b/{f}\n{body}"


def _author_notes(sc: dict) -> str:
    return {
        "PR-101": "Tighten link-loss detection: default supervision timeout 2000 ms -> 100 ms.",
        "PR-102": "Give Wi-Fi TX a longer grant window and stop BT pre-empting it, to fix Wi-Fi throughput.",
        "PR-103": "Refactor ATT buffer allocation to size from the negotiated MTU; remove duplicated checks.",
    }.get(sc["pr_id"], f"Synthetic change to {sc['function']}.")


# ----------------------------------------------------------------------------------------- jira history
def make_jira_history(rng: random.Random) -> list[dict]:
    out = []
    for a in ARCHETYPES:
        if not a["jira"]:
            continue
        jid, status, resolution = a["jira"]
        out.append(dict(jira_id=jid, summary=a["summary"], description=a["description"], status=status, resolution=resolution,
                        component=config.SUBSYSTEM_TO_COMPONENT[a["profile"]["subsystem"]], archetype=a["key"],
                        created=str(REF - timedelta(days=rng.randint(40, 400))), profile=a["profile"]))
    # extra tickets for retrieval realism: later duplicates / siblings of a few archetypes with jittered numbers
    nxt = 420
    for key in ["smp_mic", "ble_conn_fail", "hci_uart", "rf_txpower", "pm_wake", "a2dp_underrun", "att_prepare", "ble_instant"]:
        a = next(x for x in ARCHETYPES if x["key"] == key)
        p = dict(a["profile"])
        for f in ("rssi_dbm", "pta_denials_per_s", "retransmissions"):
            if p.get(f) is not None:
                p[f] = p[f] + rng.choice([-3, -2, 2, 3])
        out.append(dict(jira_id=f"WCONN-{nxt}", summary=a["summary"], description=a["description"] + " Seen again on a later build.",
                        status="Closed - Duplicate", resolution=f"Duplicate of {a['jira'][0]}",
                        component=config.SUBSYSTEM_TO_COMPONENT[p["subsystem"]], archetype=key,
                        created=str(REF - timedelta(days=rng.randint(5, 39))), profile=p))
        nxt += rng.randint(3, 9)
    out.sort(key=lambda t: t["jira_id"])
    return out


# ----------------------------------------------------------------------------------------- serialisers
def _j(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, indent=1) + "\n").encode()


def _lines(head: dict, key: str, items: list) -> bytes:
    h = json.dumps(head, sort_keys=True)[:-1]
    body = ",\n".join(json.dumps(i, sort_keys=True) for i in items)
    return (f'{h},"{key}":[\n{body}\n]}}\n').encode()


def build_sqlite(tests: list[dict], days: dict[str, list[int]]) -> bytes:
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "h.sqlite"
        con = sqlite3.connect(str(path))
        con.execute("PRAGMA journal_mode=OFF")
        con.execute("PRAGMA page_size=4096")
        con.execute("CREATE TABLE runs (test_id TEXT NOT NULL, run_index INTEGER NOT NULL, run_date TEXT NOT NULL, status TEXT NOT NULL, PRIMARY KEY (test_id, run_index))")
        con.execute("CREATE INDEX idx_runs_status ON runs(status, test_id)")
        rows = []
        for t in tests:
            fails = set(days[t["test_id"]])
            for i in range(1, config.HISTORY_RUNS + 1):
                rows.append((t["test_id"], i, str(REF - timedelta(days=i)), "fail" if i in fails else "pass"))
        con.executemany("INSERT INTO runs VALUES (?,?,?,?)", rows)
        con.commit()
        con.close()
        return path.read_bytes()


# ----------------------------------------------------------------------------------------- build
def build() -> dict[str, bytes]:
    rng = random.Random(config.SEED)
    tests = make_catalog(rng)
    days = make_history(rng, tests)
    scenarios = _pr_scenarios(rng)
    dep, fault_tests = calibrate(tests, days, scenarios, config.SEED)
    files: dict[str, bytes] = {}
    files["data/test_catalog.json"] = _lines({"count": len(tests), "seed": config.SEED}, "tests", tests)
    files["data/historical_runs.sqlite"] = build_sqlite(tests, days)
    files["data/dependency_map.json"] = _dep_bytes(dep)
    for c in CHUNKS:
        files[f"data/bt_specs_kb/{c['chunk_id']}.json"] = _j({**c, "verified": False,
                                                              "provenance": "paraphrase; verify against the public spec before demo"})
    files["data/jira_history.json"] = _j(make_jira_history(random.Random(config.SEED + 1)))
    for sc in scenarios:
        named = sc["pr_id"] in {"PR-101", "PR-102", "PR-103"}
        root = f"sample_prs/{sc['pr_id']}" if named else f"data/eval_prs/{sc['pr_id']}"
        files[f"{root}/change.diff"] = _diff_for(sc).encode()
        meta = dict(pr_id=sc["pr_id"], title=sc["title"], author_notes=_author_notes(sc), diff_file="change.diff",
                    file=sc["file"], function=sc["function"], subsystem=sc["sub"],
                    fault=dict(sc["fault"], test_id=fault_tests[sc["pr_id"]]), expected=sc.get("expected", {}))
        if sc["target"]:
            meta["expected"]["selected_count"] = sc["target"]
        if sc.get("miss"):
            meta["expected"]["designed_miss"] = "dependency map has no entry for this function (stale map); fault test only reachable at file level"
        files[f"{root}/meta.json"] = _j(meta)
    return files


def _dep_bytes(dep: DependencyMap) -> bytes:
    sym = ",\n".join(f' "{k}":{json.dumps(v, sort_keys=True)}' for k, v in sorted(dep.symbols.items()))
    fil = ",\n".join(f' "{k}":{json.dumps(v, sort_keys=True)}' for k, v in sorted(dep.files.items()))
    return (f'{{\n"files":{{\n{fil}\n}},\n"symbols":{{\n{sym}\n}}\n}}\n').encode()
