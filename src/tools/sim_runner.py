"""WirelessSimRunner (deterministic tool): runs a SelectedTestPlan on a simulated testbed, injects the PR's
HCI / PTA / assert fault into the test that catches it, and writes raw logs in the 3 documented formats
(data/log_formats.md). No LLM, no network, no randomness beyond seeds derived from test ids."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path

from src import config
from src.data_access import TestCase, cached_catalog
from src.schemas import SelectedTestPlan

# Line numbers of the key events in injected HCI logs (matches the design example: 412, 418, 431).
CONN_LINE, RSSI_LINE, DISC_LINE = 412, 418, 431
HANDLE = "0x0040"


# ----------------------------------------------------------------------------- renderers (pure)
def render_hci_log(test_id: str, subsystem: str, *, status: str = "0x08", interval_units: int = 6, latency: int = 0,
                   lsto_units: int = 10, rssi: int = -84, conn_line: int = CONN_LINE, seed: int = 0) -> tuple[str, dict]:
    """Return (text, expected) where expected lists the true key line numbers. status 0x3E => connection never
    established; any other non-benign status is delivered in Disconnection_Complete."""
    rnd = random.Random(f"{test_id}-{seed}")
    lines = ["# format: hci-text/1", f"# test: {test_id}", f"# subsystem: {subsystem}"]
    lines.append(f"[{len(lines) + 1:06d}] 0.000000 < HCI_CMD  LE_Create_Connection interval_min={interval_units} "
                 f"interval_max={interval_units} latency={latency} supervision_timeout={lsto_units}")
    lines.append(f"[{len(lines) + 1:06d}] 0.001200 > HCI_EVT  Command_Status status=0x00")
    failed_to_connect = status.upper() == "0X3E"

    def filler(until: int) -> None:
        while len(lines) < until - 1:
            n = len(lines) + 1
            lines.append(f"[{n:06d}] {n * 0.0302:.6f} > HCI_ACL   handle={HANDLE} len={rnd.choice([27, 27, 244, 251])} pb=0x02")

    if failed_to_connect:
        rssi_line = conn_line - 7
        filler(rssi_line)
        lines.append(f"[{len(lines) + 1:06d}] {len(lines) * 0.0302:.6f} > HCI_EVT  LE_RSSI handle={HANDLE} rssi={rssi}")
        filler(conn_line)
        lines.append(f"[{len(lines) + 1:06d}] {len(lines) * 0.0302:.6f} > HCI_EVT  LE_Connection_Complete status={status.upper().replace('0X', '0x')} "
                     f"handle={HANDLE} interval=0 latency=0 supervision_timeout=0")
        refs = [rssi_line, conn_line]
    else:
        filler(conn_line)
        lines.append(f"[{len(lines) + 1:06d}] {len(lines) * 0.0302:.6f} > HCI_EVT  LE_Connection_Complete status=0x00 handle={HANDLE} "
                     f"interval={interval_units} latency={latency} supervision_timeout={lsto_units}")
        rssi_line, disc_line = conn_line + 6, conn_line + 19
        filler(rssi_line)
        lines.append(f"[{len(lines) + 1:06d}] {len(lines) * 0.0302:.6f} > HCI_EVT  LE_RSSI handle={HANDLE} rssi={rssi}")
        filler(disc_line)
        lines.append(f"[{len(lines) + 1:06d}] {len(lines) * 0.0302:.6f} > HCI_EVT  Disconnection_Complete status=0x00 handle={HANDLE} "
                     f"reason={status.upper().replace('0X', '0x')}")
        refs = [conn_line, rssi_line, disc_line]
    return "\n".join(lines) + "\n", {"log_line_refs": refs}


def render_hci_pass_log(test_id: str, subsystem: str) -> str:
    rnd = random.Random(test_id)
    iv, lat, lsto = rnd.choice([6, 12, 24, 40]), rnd.choice([0, 0, 1]), rnd.choice([200, 400])
    return "\n".join([
        "# format: hci-text/1", f"# test: {test_id}", f"# subsystem: {subsystem}",
        f"[000004] 0.000000 < HCI_CMD  LE_Create_Connection interval_min={iv} interval_max={iv} latency={lat} supervision_timeout={lsto}",
        f"[000005] 0.012000 > HCI_EVT  LE_Connection_Complete status=0x00 handle={HANDLE} interval={iv} latency={lat} supervision_timeout={lsto}",
        f"[000006] 0.900000 > HCI_EVT  LE_RSSI handle={HANDLE} rssi={rnd.randint(-62, -48)}",
        f"[000007] 4.000000 > HCI_EVT  Disconnection_Complete status=0x00 handle={HANDLE} reason=0x16",
    ]) + "\n"


def render_pta_log(test_id: str, subsystem: str, *, peak_denials: int = 19, retx: int = 58, throughput_kbps: int = 395,
                   glitch: bool = True, seed: int = 0) -> tuple[str, dict]:
    """Per-second buckets 12..15; the peak bucket carries `peak_denials` PTA_DENY events."""
    rnd = random.Random(f"{test_id}-{seed}")
    lines = ["# format: coex-pta/1", f"# test: {test_id}", f"# subsystem: {subsystem}"]
    seconds = [12, 13, 14, 15]
    peak_sec = 13
    sco = int(retx * 0.3)
    peak_deny_lines: list[int] = []
    glitch_line = None
    for sec in seconds:
        n = peak_denials if sec == peak_sec else max(0, min(peak_denials - 4, rnd.randint(1, 3)))
        for i in range(n):
            t = sec + (i + 1) / (n + 2)
            lines.append(f"t={t:.3f} PTA_REQ src=BT prio=HIGH")
            lines.append(f"t={t + 0.0005:.3f} PTA_DENY src=BT reason=WIFI_TX")
            if sec == peak_sec:
                peak_deny_lines.append(len(lines))
        lines.append(f"t={sec + 0.99:.3f} PTA_GRANT src=BT")
        if sec == peak_sec:
            lines.append(f"t={sec + 0.995:.3f} STAT window_s=1 bt_duty_pct=42 wifi_duty_pct=71 sco_retx={sco} acl_retx={retx - sco} "
                         f"throughput_kbps={throughput_kbps}")
            if glitch:
                lines.append(f"t={sec + 0.5:.3f} EVT A2DP_GLITCH duration_ms=120")
                glitch_line = len(lines)
        else:
            lines.append(f"t={sec + 0.995:.3f} STAT window_s=1 bt_duty_pct=18 wifi_duty_pct=22 sco_retx=1 acl_retx=2 "
                         f"throughput_kbps={throughput_kbps + 1500}")
    refs = sorted({peak_deny_lines[0], peak_deny_lines[-1]} | ({glitch_line} if glitch_line else set()))
    return "\n".join(lines) + "\n", {"log_line_refs": refs}


def render_pta_pass_log(test_id: str, subsystem: str) -> str:
    return "\n".join([
        "# format: coex-pta/1", f"# test: {test_id}", f"# subsystem: {subsystem}",
        "t=12.100 PTA_REQ src=BT prio=HIGH", "t=12.101 PTA_GRANT src=BT",
        "t=12.995 STAT window_s=1 bt_duty_pct=20 wifi_duty_pct=25 sco_retx=0 acl_retx=1 throughput_kbps=1900",
    ]) + "\n"


def render_crash_log(test_id: str, subsystem: str, *, assert_location: str = "ble_gatt_server.c:287", cond: str = "p_buf != NULL",
                     task: str = "BLE_GATT_SRV", pc: str = "0x0804A2C6", heap: int = 1024, write_len: int = 512,
                     null_deref: bool = True) -> tuple[str, dict]:
    lines = ["# format: fw-crash/1", f"# test: {test_id}", f"# subsystem: {subsystem}", "=== FIRMWARE CRASH DUMP ===",
             "reason: ASSERT", f"task: {task}", f"pc: {pc}", f"assert: {assert_location} ({cond})"]
    if null_deref:
        lines.append("fault: NULL_DEREF addr=0x00000000")
    lines += [f"last_att_op: WRITE_REQ len={write_len}", f"heap_watermark_bytes: {heap}", "=== END ==="]
    return "\n".join(lines) + "\n", {"log_line_refs": [8]}


# ----------------------------------------------------------------------------- runner
@dataclass
class RunResult:
    pr_id: str
    out_dir: Path
    results: dict[str, str] = field(default_factory=dict)  # test_id -> pass | fail
    failing_tests: list[str] = field(default_factory=list)
    fault_injected: bool = False

    @property
    def executed(self) -> int:
        return len(self.results)


class WirelessSimRunner:
    name = "WirelessSimRunner"

    def __init__(self, data_dir: Path | None = None):
        self.by_id: dict[str, TestCase] = {t.test_id: t for t in cached_catalog(data_dir)}

    def run(self, plan: SelectedTestPlan, fault: dict | None, out_dir: Path | None = None) -> RunResult:
        out = Path(out_dir) if out_dir else config.RUNS_DIR / (plan.pr_id or "PR")
        out.mkdir(parents=True, exist_ok=True)
        res = RunResult(pr_id=plan.pr_id, out_dir=out)
        fault_test = fault["test_id"] if fault else None
        for tid in plan.selected_test_ids:
            t = self.by_id[tid]
            d = out / tid
            d.mkdir(exist_ok=True)
            if fault and tid == fault_test:
                self._write_fault(d, t, fault)
                res.results[tid] = "fail"
                res.failing_tests.append(tid)
                res.fault_injected = True
            else:
                self._write_pass(d, t)
                res.results[tid] = "pass"
        (out / "results.json").write_text(json.dumps({"pr_id": plan.pr_id, "executed": res.executed, "results": res.results,
                                                      "fault_injected": res.fault_injected}, indent=1, sort_keys=True))
        return res

    # ------------------------------------------------------------------ internals
    @staticmethod
    def _write_pass(d: Path, t: TestCase) -> None:
        if t.subsystem in ("COEX_PTA", "BT_A2DP"):
            (d / "pta.log").write_text(render_pta_pass_log(t.test_id, t.subsystem))
        else:
            (d / "hci.log").write_text(render_hci_pass_log(t.test_id, t.subsystem))

    @staticmethod
    def _write_fault(d: Path, t: TestCase, f: dict) -> None:
        kind = f["kind"]
        if kind in ("hci_timeout", "conn_failed", "smp_mic"):
            text, _ = render_hci_log(t.test_id, t.subsystem, status=f["status"], interval_units=f["interval_units"],
                                     latency=f["latency"], lsto_units=f["lsto_units"], rssi=f["rssi"])
            (d / "hci.log").write_text(text)
            if f.get("pta_denials"):
                pta, _ = render_pta_log(t.test_id, t.subsystem, peak_denials=f["pta_denials"], retx=6, throughput_kbps=1500, glitch=False)
                (d / "pta.log").write_text(pta)
        elif kind == "pta_glitch":
            pta, _ = render_pta_log(t.test_id, t.subsystem, peak_denials=f["pta_denials"], retx=f["retx"],
                                    throughput_kbps=f["throughput_kbps"], glitch="a2dp_glitch" in f.get("symptoms", []))
            (d / "pta.log").write_text(pta)
        elif kind == "gatt_assert":
            text, _ = render_crash_log(t.test_id, t.subsystem, assert_location=f["assert_location"], task=f["task"], pc=f["pc"],
                                       heap=f["heap_watermark"] if "heap_watermark" in f else 1024, write_len=f["write_len"],
                                       null_deref="null_deref" in f.get("symptoms", []))
            (d / "crash.log").write_text(text)
        else:
            raise ValueError(f"unknown fault kind {kind!r}")
