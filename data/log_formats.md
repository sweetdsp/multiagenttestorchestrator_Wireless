# Synthetic log formats (grammar)

All three formats are plain UTF-8 text, one record per line, with a 3-line header. Everything is synthetic.
`log_line_refs` in FailureFacts are 1-based file line numbers.

```
# format: <hci-text/1 | coex-pta/1 | fw-crash/1>
# test: <test_id>
# subsystem: <SUBSYSTEM>
```

## 1. `hci.log` — HCI / btsnoop-style text (`hci-text/1`)

```
[<seq:6d>] <t_s> <dir> <kind> <name> <key=value ...>
dir  : '<' host to controller, '>' controller to host
kind : HCI_CMD | HCI_EVT | HCI_ACL
```

| Record | Fields | Meaning |
| --- | --- | --- |
| `HCI_CMD LE_Create_Connection` | `interval_min interval_max latency supervision_timeout` | Requested parameters. interval unit 1.25 ms, supervision timeout unit 10 ms |
| `HCI_EVT LE_Connection_Complete` | `status handle interval latency supervision_timeout` | status `0x00` = established; `0x3E` = failed to be established (interval=0) |
| `HCI_EVT LE_RSSI` | `handle rssi` | RSSI sample in dBm (last one wins) |
| `HCI_EVT Disconnection_Complete` | `status handle reason` | `reason` is the HCI error code. `0x00` and `0x16` are benign; anything else marks the test failed |
| `HCI_ACL` | `handle len pb` | Data filler, ignored |

Extracted: `hci_status_code`, `hci_status_name`, `conn_interval_ms` (= units x 1.25), `peripheral_latency`,
`supervision_timeout_ms` (= units x 10), `rssi_dbm`; `log_line_refs` = connection-complete line, last RSSI line, disconnection line.

## 2. `pta.log` — BT / Wi-Fi coexistence stream (`coex-pta/1`)

```
t=<seconds> PTA_REQ  src=BT prio=<HIGH|LOW>
t=<seconds> PTA_GRANT src=BT
t=<seconds> PTA_DENY  src=BT reason=<WIFI_TX|...>
t=<seconds> STAT window_s=1 bt_duty_pct=<n> wifi_duty_pct=<n> sco_retx=<n> acl_retx=<n> throughput_kbps=<n>
t=<seconds> EVT A2DP_GLITCH duration_ms=<n>
```

Extracted: `pta_denials_per_s` = peak count of `PTA_DENY` in any whole second; `retransmissions` = peak (`sco_retx` + `acl_retx`) over
`STAT` windows; `throughput_kbps` = minimum over `STAT` windows; `symptom` gets `a2dp_glitch` if an `EVT A2DP_GLITCH` exists.
The stream marks a failure when it has a glitch or a peak of at least 10 denials per second (`config.PTA_FAILURE_DENIALS_PER_S`).

## 3. `crash.log` — firmware crash dump (`fw-crash/1`)

```
=== FIRMWARE CRASH DUMP ===
reason: ASSERT
task: <task name>
pc: 0x<8 hex>
assert: <file.c>:<line> (<condition>)
fault: NULL_DEREF addr=0x00000000        (optional)
last_att_op: WRITE_REQ len=<bytes>
heap_watermark_bytes: <n>
=== END ===
```

Extracted: `assert_location` (`file:line`), `crash_task`, `crash_pc`, `heap_watermark_bytes`; `symptom` gets `crash`,
`null_deref` (fault line) and `large_write` (last ATT write at least 256 bytes, `config.LARGE_WRITE_BYTES`).

## Merge rule

A test's logs in `runs/<PR>/<test_id>/` are merged into one FailureFacts. The test is failed if the crash dump,
the HCI log or the PTA stream marks a failure (in that priority); the failing log supplies `raw_log_path` and `log_line_refs`.
