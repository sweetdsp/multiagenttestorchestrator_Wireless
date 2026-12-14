"""Synthetic defect archetypes. Each one is a facts-like `profile` plus narrative; archetypes with a `jira`
entry become past tickets in data/jira_history.json, the others ("novel") only feed the NEW_DEFECT eval cases.
All values are synthetic."""

from __future__ import annotations

from src.hci_codes import HCI_STATUS_NAMES as HCI_NAMES  # noqa: E402


def profile(subsystem, code=None, *, interval=None, latency=None, lsto=None, rssi=None, pta=None,
            assert_loc=None, retx=None, thr=None, symptoms=()):
    return {
        "subsystem": subsystem,
        "hci_status_code": code,
        "hci_status_name": HCI_NAMES.get(code) if code else None,
        "conn_interval_ms": interval,
        "peripheral_latency": latency,
        "supervision_timeout_ms": lsto,
        "rssi_dbm": rssi,
        "pta_denials_per_s": pta,
        "assert_location": assert_loc,
        "retransmissions": retx,
        "throughput_kbps": thr,
        "symptom": ",".join(symptoms) if symptoms else None,
    }


# jira = (id, status, resolution/closing note)
ARCHETYPES: list[dict] = [
    # ---- existing tickets -------------------------------------------------------------------------
    dict(key="pta_a2dp", jira=("WCONN-312", "Resolved", "Wi-Fi TX grant window starved BT; arbiter priority table fixed"),
         profile=profile("COEX_PTA", pta=21, retx=64, thr=380, symptoms=("a2dp_glitch", "high_retx", "throughput_drop")),
         summary="[Coex/PTA] A2DP audio glitch during Wi-Fi TX bursts, PTA denial storm",
         description="Audible A2DP glitch while Wi-Fi transmits. Arbiter denied BT requests during the Wi-Fi TX grant window. Retransmission spike and throughput drop observed."),
    dict(key="ble_lsto_lowrssi", jira=("WCONN-418", "Closed - Different Root Cause", "Peer sleep-clock drift, not a link-layer defect"),
         profile=profile("BLE_ACL_LINK", "0x08", interval=30.0, latency=0, lsto=150, rssi=-86, symptoms=("short_lsto", "low_rssi")),
         summary="[BLE/ACL] 0x08 Connection Timeout at weak RSSI with short supervision timeout",
         description="Link dropped with Connection Timeout when RSSI fell below -80 dBm. Supervision timeout configured short. Closed: the cause was peer sleep clock drift."),
    dict(key="gatt_null", jira=("WCONN-355", "Resolved", "Missing allocation check in ATT buffer path"),
         profile=profile("BLE_GATT", assert_loc="ble_gatt_server.c:301", symptoms=("crash", "null_deref")),
         summary="[BLE/GATT] Firmware assert, null pointer dereference in GATT server write path",
         description="GATT server asserts with a null pointer dereference after a client write. Crash dump shows the assert in ble_gatt_server.c."),
    dict(key="smp_mic", jira=("WCONN-271", "Resolved", "Nonce reuse after re-pair fixed"),
         profile=profile("BLE_SMP", "0x3D", rssi=-62, symptoms=("mic_failure",)),
         summary="[BLE/SMP] Disconnect with 0x3D MIC Failure after re-pairing",
         description="Encrypted link terminated with MIC failure shortly after pairing was repeated. Packet counter and nonce state were stale."),
    dict(key="ble_conn_fail", jira=("WCONN-290", "Resolved", "Initiator window widening corrected"),
         profile=profile("BLE_ACL_LINK", "0x3E", interval=7.5, latency=0, rssi=-70, symptoms=("conn_fail", "min_interval")),
         summary="[BLE/ACL] 0x3E Connection Failed to be Established at 7.5 ms interval",
         description="Connection attempts at the minimum 7.5 ms interval fail with Connection Failed to be Established. First connection event missed."),
    dict(key="hci_uart", jira=("WCONN-301", "Resolved", "RX ring too small for burst"),
         profile=profile("HCI_TRANSPORT", assert_loc="hci_transport.c:142", symptoms=("crash", "uart_overrun")),
         summary="[HCI] Firmware assert in UART transport on RX overrun",
         description="HCI UART RX ring overrun leads to assert in hci_transport.c during back-to-back ACL data."),
    dict(key="rf_txpower", jira=("WCONN-333", "Resolved", "TX power calibration table stale at high temperature"),
         profile=profile("RF_PHY", "0x08", interval=45.0, latency=2, lsto=500, rssi=-88, symptoms=("low_rssi", "tx_power_drop")),
         summary="[RF] Connection Timeout at high temperature, TX power dropped",
         description="At elevated temperature the PHY TX power fell and RSSI at the peer degraded until the link timed out."),
    dict(key="pm_wake", jira=("WCONN-340", "Resolved", "Wake-up race with sleep clock"),
         profile=profile("POWER_MGMT", assert_loc="power_mgmt.c:88", symptoms=("crash", "wake_race")),
         summary="[Power] Assert after deep-sleep wake-up race",
         description="Firmware asserts in power_mgmt.c when a radio event fires during deep sleep exit."),
    dict(key="coex_retx", jira=("WCONN-366", "Open", None),
         profile=profile("COEX_PTA", pta=14, retx=120, thr=210, symptoms=("high_retx", "throughput_drop", "sco_retx")),
         summary="[Coex/PTA] SCO retransmission spike and throughput drop under Wi-Fi load",
         description="SCO and ACL retransmissions spike while Wi-Fi duty cycle is high. Throughput collapses."),
    dict(key="a2dp_underrun", jira=("WCONN-372", "Resolved", "Encoder pacing timer drift"),
         profile=profile("BT_A2DP", thr=300, symptoms=("a2dp_glitch", "underrun")),
         summary="[A2DP] Audio underrun from encoder pacing drift",
         description="A2DP source underruns because SBC frame pacing drifts. No coexistence involvement."),
    dict(key="att_prepare", jira=("WCONN-388", "Resolved", "Prepare-write queue overflow check"),
         profile=profile("BLE_GATT", assert_loc="ble_att.c:512", symptoms=("crash", "prepare_write_overflow")),
         summary="[BLE/ATT] Assert on prepare-write queue overflow",
         description="Many Prepare Write requests overflow the ATT queue and trip an assert in ble_att.c."),
    dict(key="ble_instant", jira=("WCONN-404", "Resolved", "Instant handling off by one on wrap"),
         profile=profile("BLE_ACL_LINK", "0x28", interval=15.0, latency=0, rssi=-60, symptoms=("instant_passed",)),
         summary="[BLE/ACL] 0x28 Instant Passed on connection update",
         description="Connection update procedure failed with Instant Passed when the event counter wrapped."),
    # ---- novel (no ticket yet): drive NEW_DEFECT eval cases ---------------------------------------
    dict(key="n_ll_timeout", jira=None,
         profile=profile("BLE_ACL_LINK", "0x22", interval=50.0, latency=4, lsto=2000, rssi=-55, symptoms=("ll_timeout",)),
         summary="", description=""),
    dict(key="n_param_reject", jira=None,
         profile=profile("BLE_ACL_LINK", "0x3B", interval=4000.0, latency=499, lsto=32000, rssi=-58, symptoms=("param_reject",)),
         summary="", description=""),
    dict(key="n_coex_assert", jira=None,
         profile=profile("COEX_PTA", assert_loc="pta_arbiter.c:210", symptoms=("crash", "arbiter_deadlock")),
         summary="", description=""),
    dict(key="n_a2dp_assert", jira=None,
         profile=profile("BT_A2DP", assert_loc="a2dp_source.c:77", symptoms=("crash", "codec_reconfig")),
         summary="", description=""),
    dict(key="n_phy_assert", jira=None,
         profile=profile("RF_PHY", assert_loc="rf_phy.c:455", symptoms=("crash", "pll_unlock")),
         summary="", description=""),
    dict(key="n_hci_unspec", jira=None,
         profile=profile("HCI_TRANSPORT", "0x1F", symptoms=("flow_control_stall",)),
         summary="", description=""),
    dict(key="n_pm_timeout", jira=None,
         profile=profile("POWER_MGMT", "0x08", interval=1000.0, latency=30, lsto=6000, rssi=-60, symptoms=("sleep_clock_drift",)),
         summary="", description=""),
    dict(key="n_smp_assert", jira=None,
         profile=profile("BLE_SMP", assert_loc="ble_smp.c:640", symptoms=("crash", "key_distribution")),
         summary="", description=""),
]

BY_KEY = {a["key"]: a for a in ARCHETYPES}
