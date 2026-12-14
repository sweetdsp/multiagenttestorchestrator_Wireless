"""LogParsers (deterministic tool): regex / state-machine parsing of the 3 synthetic log formats into frozen
FailureFacts (I3). Grammar: data/log_formats.md. No LLM ever touches these values."""

from __future__ import annotations

import re
from pathlib import Path

from src import config
from src.hci_codes import status_name
from src.schemas import FailureFacts

_HDR = re.compile(r"^# (test|subsystem): (\S+)\s*$")
_KV = re.compile(r"(\w+)=(\S+)")
_HCI_LINE = re.compile(r"^\[(\d+)\] (\S+) ([<>]) (HCI_CMD|HCI_EVT|HCI_ACL)\s+(\S+)(.*)$")
_PTA_LINE = re.compile(r"^t=(\d+\.\d+) (PTA_REQ|PTA_DENY|PTA_GRANT|STAT|EVT)\b(.*)$")


def _headers(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines()[:6]:
        m = _HDR.match(line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def _kv(rest: str) -> dict[str, str]:
    return dict(_KV.findall(rest))


# ----------------------------------------------------------------------------- HCI (state machine over events)
def parse_hci_log(text: str) -> dict:
    """Returns partial facts plus `failed` and `refs`. State: command params -> connection complete -> rssi -> disconnect."""
    f: dict = {"failed": False, "refs": []}
    last_rssi_line = None
    for lineno, line in enumerate(text.splitlines(), start=1):
        m = _HCI_LINE.match(line)
        if not m:
            continue
        _, _, _, kind, name, rest = m.groups()
        kv = _kv(rest)
        if kind == "HCI_CMD" and name == "LE_Create_Connection":
            f["conn_interval_ms"] = int(kv["interval_max"]) * 1.25
            f["peripheral_latency"] = int(kv["latency"])
            f["supervision_timeout_ms"] = float(int(kv["supervision_timeout"]) * 10)
        elif kind == "HCI_EVT" and name == "LE_Connection_Complete":
            status = kv["status"].upper().replace("0X", "0x")
            if status != "0x00":
                f.update(failed=True, hci_status_code=status)
                f["refs"].append(lineno)
            else:
                f["conn_interval_ms"] = int(kv["interval"]) * 1.25
                f["peripheral_latency"] = int(kv["latency"])
                f["supervision_timeout_ms"] = float(int(kv["supervision_timeout"]) * 10)
                f["refs"].append(lineno)
        elif kind == "HCI_EVT" and name == "LE_RSSI":
            f["rssi_dbm"] = int(kv["rssi"])
            last_rssi_line = lineno
        elif kind == "HCI_EVT" and name == "Disconnection_Complete":
            reason = kv["reason"].upper().replace("0X", "0x")
            if reason not in config.BENIGN_DISCONNECT_REASONS:
                f.update(failed=True, hci_status_code=reason)
                f["refs"].append(lineno)
    if last_rssi_line is not None:
        f["refs"].append(last_rssi_line)
    f["refs"] = sorted(set(f["refs"]))
    if f.get("hci_status_code"):
        f["hci_status_name"] = status_name(f["hci_status_code"])
    return f


# ----------------------------------------------------------------------------- coexistence / PTA stream
def parse_pta_log(text: str) -> dict:
    deny_per_sec: dict[int, int] = {}
    peak_retx = 0
    min_thr: int | None = None
    glitch = False
    refs: list[int] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        m = _PTA_LINE.match(line)
        if not m:
            continue
        t, kind, rest = float(m.group(1)), m.group(2), m.group(3)
        kv = _kv(rest)
        if kind == "PTA_DENY":
            sec = int(t)
            deny_per_sec[sec] = deny_per_sec.get(sec, 0) + 1
        elif kind == "STAT":
            peak_retx = max(peak_retx, int(kv.get("sco_retx", 0)) + int(kv.get("acl_retx", 0)))
            thr = int(kv["throughput_kbps"])
            min_thr = thr if min_thr is None else min(min_thr, thr)
        elif kind == "EVT" and rest.strip().startswith("A2DP_GLITCH"):
            glitch = True
            refs.append(lineno)
    peak = max(deny_per_sec.values()) if deny_per_sec else 0
    peak_sec = max(deny_per_sec, key=lambda s: (deny_per_sec[s], -s)) if deny_per_sec else None
    if peak_sec is not None:  # reference the first and last deny line of the peak second
        deny_lines = [n for n, line in enumerate(text.splitlines(), start=1)
                      if (m := _PTA_LINE.match(line)) and m.group(2) == "PTA_DENY" and int(float(m.group(1))) == peak_sec]
        refs += [deny_lines[0], deny_lines[-1]]
    return {"failed": glitch or peak >= config.PTA_FAILURE_DENIALS_PER_S, "pta_denials_per_s": peak,
            "retransmissions": peak_retx, "throughput_kbps": min_thr, "a2dp_glitch": glitch, "refs": sorted(set(refs))}


# ----------------------------------------------------------------------------- firmware crash dump
def parse_crash_log(text: str) -> dict:
    if "=== FIRMWARE CRASH DUMP ===" not in text:
        return {"failed": False, "refs": []}
    f: dict = {"failed": True, "refs": [], "symptoms": ["crash"]}
    for lineno, line in enumerate(text.splitlines(), start=1):
        if line.startswith("task: "):
            f["crash_task"] = line[6:].strip()
        elif line.startswith("pc: "):
            f["crash_pc"] = line[4:].strip()
        elif line.startswith("assert: "):
            m = re.match(r"assert: (\S+?:\d+)\b", line)
            if m:
                f["assert_location"] = m.group(1)
                f["refs"].append(lineno)
        elif line.startswith("fault: NULL_DEREF"):
            f["symptoms"].append("null_deref")
        elif line.startswith("last_att_op: "):
            m = re.search(r"len=(\d+)", line)
            if m and int(m.group(1)) >= config.LARGE_WRITE_BYTES:
                f["symptoms"].append("large_write")
        elif line.startswith("heap_watermark_bytes: "):
            f["heap_watermark_bytes"] = int(line.split(":")[1])
    return f


# ----------------------------------------------------------------------------- per-test merge
LOG_FILES = ("hci.log", "pta.log", "crash.log")


def _display_path(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(config.ROOT))
    except ValueError:
        return str(p)


def parse_run(test_dir: Path, test_id: str | None = None, subsystem: str | None = None) -> FailureFacts | None:
    """Parse every log in a test's run directory and merge into one frozen FailureFacts; None if the test passed."""
    test_dir = Path(test_dir)
    parsed: dict[str, dict] = {}
    texts: dict[str, str] = {}
    for name in LOG_FILES:
        p = test_dir / name
        if p.exists():
            texts[name] = p.read_text()
    if not texts:
        return None
    if "hci.log" in texts:
        parsed["hci.log"] = parse_hci_log(texts["hci.log"])
    if "pta.log" in texts:
        parsed["pta.log"] = parse_pta_log(texts["pta.log"])
    if "crash.log" in texts:
        parsed["crash.log"] = parse_crash_log(texts["crash.log"])
    # a test fails if its primary signal fails: crash > hci > pta (the PTA stream alone is the primary for coexistence tests)
    primary = next((n for n in ("crash.log", "hci.log", "pta.log") if parsed.get(n, {}).get("failed")), None)
    if primary is None:
        return None
    hdr = _headers(texts[primary])
    facts: dict = {
        "test_id": test_id or hdr.get("test") or test_dir.name,
        "subsystem": subsystem or hdr.get("subsystem") or "UNKNOWN",
        "raw_log_path": _display_path(test_dir / primary),
        "log_line_refs": tuple(parsed[primary]["refs"]),
    }
    symptoms: list[str] = []
    h = parsed.get("hci.log")
    if h and h["failed"]:
        for k in ("hci_status_code", "hci_status_name", "conn_interval_ms", "peripheral_latency", "supervision_timeout_ms", "rssi_dbm"):
            if k in h:
                facts[k] = h[k]
    p = parsed.get("pta.log")
    if p:
        facts["pta_denials_per_s"] = p["pta_denials_per_s"]
        if primary == "pta.log":
            facts["retransmissions"] = p["retransmissions"]
            facts["throughput_kbps"] = p["throughput_kbps"]
        if p["a2dp_glitch"]:
            symptoms.append("a2dp_glitch")
    c = parsed.get("crash.log")
    if c and c["failed"]:
        for k in ("assert_location", "crash_task", "crash_pc", "heap_watermark_bytes"):
            if k in c:
                facts[k] = c[k]
        symptoms += c["symptoms"]
    if symptoms:
        facts["symptom"] = ",".join(dict.fromkeys(symptoms))
    return FailureFacts(**facts)


def parse_failures(run_dir: Path, results: dict[str, str]) -> list[FailureFacts]:
    out = []
    for tid, status in sorted(results.items()):
        if status == "fail":
            f = parse_run(Path(run_dir) / tid, test_id=tid)
            if f is not None:
                out.append(f)
    return out
