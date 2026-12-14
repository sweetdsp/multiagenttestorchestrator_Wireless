"""Public-spec knowledge-base chunks (one JSON per clause).

IMPORTANT: these are concise paraphrases written without access to the Bluetooth Core Specification PDF, so
every chunk carries verified=false. Before an interview, re-check each chunk's text and section number against
the Core Spec / A2DP spec and flip `verified` to true (design Section 3 requires the KB to store the exact clause
text). The GuardrailVerifierAgent quotes only from these chunks, so fixing a chunk here fixes every citation.
"""

CHUNKS = [
    dict(chunk_id="core_v4_partE_7.8.12", spec="Bluetooth Core Specification", section="Vol 4, Part E, 7.8.12",
         title="LE Create Connection command parameters",
         text=("LE Create Connection command. Connection_Interval_Min and Connection_Interval_Max range 0x0006 to 0x0C80 "
               "(7.5 ms to 4 s) in units of 1.25 ms. Max_Latency range 0x0000 to 0x01F3. "
               "Supervision_Timeout range 0x000A to 0x0C80 (100 ms to 32 s); shall be larger than "
               "(1 + Max_Latency) * Connection_Interval_Max * 2. Time = N * 10 ms."),
         keywords="supervision timeout connection interval latency create connection LSTO range minimum 100 ms 7.5 ms"),
    dict(chunk_id="core_v4_partE_7.8.18", spec="Bluetooth Core Specification", section="Vol 4, Part E, 7.8.18",
         title="LE Connection Update command parameters",
         text=("LE Connection Update command. The Supervision_Timeout and connection interval limits follow the same ranges as "
               "LE Create Connection. The Controller shall reject parameters where the supervision timeout is not larger than "
               "(1 + Max_Latency) * Connection_Interval_Max * 2. A status of 0x3B Unacceptable Connection Parameters may be returned."),
         keywords="connection update supervision timeout parameters reject unacceptable connection parameters"),
    dict(chunk_id="core_v1_partF_0x08", spec="Bluetooth Core Specification", section="Vol 1, Part F, 2",
         title="Error code 0x08 Connection Timeout",
         text=("Error code 0x08, Connection Timeout: the connection timed out because no valid packet was received within "
               "the supervision timeout. Reported in the Disconnection Complete event reason."),
         keywords="0x08 connection timeout disconnection complete supervision timeout link loss"),
    dict(chunk_id="core_v1_partF_0x3E", spec="Bluetooth Core Specification", section="Vol 1, Part F, 2",
         title="Error code 0x3E Connection Failed to be Established",
         text=("Error code 0x3E, Connection Failed to be Established: the Link Layer did not receive a packet from the peer "
               "in the first connection event, so the connection was not established. Reported in LE Connection Complete."),
         keywords="0x3E connection failed to be established first connection event initiator"),
    dict(chunk_id="core_v1_partF_0x3D", spec="Bluetooth Core Specification", section="Vol 1, Part F, 2",
         title="Error code 0x3D Connection Terminated due to MIC Failure",
         text=("Error code 0x3D, Connection Terminated due to MIC Failure: the Link Layer received an encrypted packet whose "
               "message integrity check failed, and terminated the connection."),
         keywords="0x3D MIC failure encryption nonce packet counter terminated"),
    dict(chunk_id="core_v1_partF_0x13", spec="Bluetooth Core Specification", section="Vol 1, Part F, 2",
         title="Error code 0x13 Remote User Terminated Connection",
         text="Error code 0x13, Remote User Terminated Connection: the remote device terminated the connection on user request.",
         keywords="0x13 remote user terminated connection"),
    dict(chunk_id="core_v1_partF_0x22", spec="Bluetooth Core Specification", section="Vol 1, Part F, 2",
         title="Error code 0x22 LMP / LL Response Timeout",
         text=("Error code 0x22, LMP Response Timeout / LL Response Timeout: a Link Layer control procedure did not receive "
               "the expected response within its 40 s procedure response timeout."),
         keywords="0x22 response timeout procedure control link layer"),
    dict(chunk_id="core_v1_partF_0x28", spec="Bluetooth Core Specification", section="Vol 1, Part F, 2",
         title="Error code 0x28 Instant Passed",
         text=("Error code 0x28, Instant Passed: an LMP PDU or LL control PDU with an instant was received after that instant "
               "had already passed, for example during a connection update."),
         keywords="0x28 instant passed connection update event counter"),
    dict(chunk_id="core_v1_partF_0x3B", spec="Bluetooth Core Specification", section="Vol 1, Part F, 2",
         title="Error code 0x3B Unacceptable Connection Parameters",
         text="Error code 0x3B, Unacceptable Connection Parameters: the requested connection parameters were rejected.",
         keywords="0x3B unacceptable connection parameters reject"),
    dict(chunk_id="core_v1_partF_0x1F", spec="Bluetooth Core Specification", section="Vol 1, Part F, 2",
         title="Error code 0x1F Unspecified Error",
         text="Error code 0x1F, Unspecified Error: no more specific error code applies.",
         keywords="0x1F unspecified error"),
    dict(chunk_id="core_v6_partB_4.5.2", spec="Bluetooth Core Specification", section="Vol 6, Part B, 4.5.2",
         title="Supervision timer and connection events",
         text=("Supervision timer: the Link Layer starts the supervision timer at connection and restarts it on every valid "
               "packet received. If the timer reaches connSupervisionTimeout the connection is considered lost and the "
               "Link Layer exits the Connection State. Each missed connection event consumes one connection interval of the budget, "
               "so a timeout of T ms at interval I ms tolerates about T / I consecutive missed events."),
         keywords="supervision timer connSupervisionTimeout missed connection events interval budget link loss"),
    dict(chunk_id="core_v6_partB_4.5.1", spec="Bluetooth Core Specification", section="Vol 6, Part B, 4.5.1",
         title="Connection events and peripheral latency",
         text=("Connection events: the central transmits at the start of each connection event. Peripheral latency allows the "
               "peripheral to skip up to connPeripheralLatency consecutive connection events without listening, "
               "which lengthens the effective time between packets the supervision timer sees."),
         keywords="connection event peripheral latency skip central transmit anchor point"),
    dict(chunk_id="core_v6_partB_4.5.7", spec="Bluetooth Core Specification", section="Vol 6, Part B, 4.5.7",
         title="Connection update and instant",
         text=("Connection Update procedure: the central sends LL_CONNECTION_UPDATE_IND containing an Instant. "
               "The new parameters apply at the connection event whose counter equals the Instant; "
               "an instant that is already in the past is an error."),
         keywords="connection update instant LL_CONNECTION_UPDATE_IND event counter wrap"),
    dict(chunk_id="core_v2_partB_8.6.8", spec="Bluetooth Core Specification", section="Vol 2, Part B, 8.6.8",
         title="Adaptive frequency hopping",
         text=("Adaptive Frequency Hopping (AFH): a device can mark channels as bad and hop only over the good channels, "
               "so a 2.4 GHz Wi-Fi network sharing the band can be avoided. AFH reduces but does not remove "
               "time-domain coexistence conflicts."),
         keywords="adaptive frequency hopping AFH channel map wifi 2.4 GHz coexistence avoid"),
    dict(chunk_id="coex_pta_overview", spec="IEEE 802.15.2 (coexistence recommended practice) concepts", section="PTA",
         title="Packet traffic arbitration between Bluetooth and Wi-Fi",
         text=("Packet Traffic Arbitration (PTA): when Bluetooth and Wi-Fi share one antenna or the 2.4 GHz band, an arbiter "
               "grants or denies each radio's transmit request by priority. Frequent denials of Bluetooth requests while "
               "Wi-Fi transmits starve Bluetooth links, causing missed connection events, retransmissions and audio glitches."),
         keywords="PTA packet traffic arbitration wifi bluetooth grant deny priority coexistence denials starve glitch a2dp"),
    dict(chunk_id="core_v2_partB_4.4", spec="Bluetooth Core Specification", section="Vol 2, Part B, 4.4",
         title="SCO and eSCO retransmission",
         text=("eSCO links use a retransmission window to recover lost packets; SCO links have no retransmission. "
               "A rise in retransmissions indicates interference or arbitration denials, and reduces effective throughput."),
         keywords="SCO eSCO retransmission window interference throughput retransmission spike"),
    dict(chunk_id="a2dp_v1.3_sbc_streaming", spec="Advanced Audio Distribution Profile", section="Streaming",
         title="A2DP streaming and SBC frame pacing",
         text=("A2DP source sends SBC audio frames over an L2CAP streaming channel at the rate the sink consumes them. "
               "If frame delivery stalls longer than the sink buffer, the sink underruns and the user hears a glitch."),
         keywords="A2DP SBC streaming frame pacing underrun glitch sink buffer audio"),
    dict(chunk_id="core_v3_partF_3.2.9", spec="Bluetooth Core Specification", section="Vol 3, Part F, 3.2.9",
         title="Maximum attribute value length",
         text=("The maximum length of an attribute value shall be 512 octets. A write request carrying a 512-octet value needs "
               "a buffer of at least that size, plus the ATT header, on the server."),
         keywords="ATT attribute value maximum length 512 octets write request buffer allocation"),
    dict(chunk_id="core_v3_partF_3.2.8", spec="Bluetooth Core Specification", section="Vol 3, Part F, 3.2.8",
         title="ATT_MTU",
         text=("ATT_MTU is the maximum size of any ATT PDU. The default ATT_MTU for LE is 23 octets and it can be increased by the "
               "Exchange MTU procedure. A server shall size its receive buffers for the negotiated ATT_MTU."),
         keywords="ATT MTU 23 exchange MTU buffer size negotiated PDU"),
    dict(chunk_id="core_v3_partF_3.4.6", spec="Bluetooth Core Specification", section="Vol 3, Part F, 3.4.6",
         title="Prepare Write and Execute Write",
         text=("Prepare Write requests queue partial attribute values on the server until an Execute Write request arrives. "
               "The server shall be able to queue the offsets and values it accepts, or respond with a Prepare Queue Full error."),
         keywords="prepare write execute write queue full offset ATT long write"),
    dict(chunk_id="core_v3_partG_4.8", spec="Bluetooth Core Specification", section="Vol 3, Part G, 4.8",
         title="Characteristic value write and notification",
         text=("A client writes a characteristic value with Write Request or Write Command; the server responds to a request. "
               "Notifications are sent by the server without a response and must respect the negotiated ATT_MTU."),
         keywords="GATT characteristic write request command notification server ATT_MTU"),
    dict(chunk_id="core_v3_partH_3.5", spec="Bluetooth Core Specification", section="Vol 3, Part H, 3.5",
         title="SMP pairing confirm and key generation",
         text=("Pairing Confirm: each side sends a confirm value computed from its random value and pairing parameters; the "
               "peer verifies it after receiving the random value. Encryption keys derived afterwards protect each link-layer "
               "packet with a message integrity check, using a per-direction packet counter as part of the nonce."),
         keywords="SMP pairing confirm key generation MIC nonce packet counter encryption"),
    dict(chunk_id="core_v4_partA_h4", spec="Bluetooth Core Specification", section="Vol 4, Part A, 2",
         title="HCI UART transport layer",
         text=("The UART transport carries HCI packets with a one-octet packet indicator. Flow control with RTS/CTS prevents "
               "the receiver from being overrun; a receiver that cannot keep up will lose octets and desynchronise the stream."),
         keywords="HCI UART transport H4 flow control RTS CTS overrun packet indicator"),
    dict(chunk_id="core_v4_partE_4.1", spec="Bluetooth Core Specification", section="Vol 4, Part E, 4.1",
         title="ACL data flow control",
         text=("HCI ACL data flow control uses buffer credits: the host may send only as many ACL packets as the controller has "
               "advertised buffers for, and the controller returns credits with Number Of Completed Packets events."),
         keywords="ACL data flow control credits buffers number of completed packets host controller"),
    dict(chunk_id="core_v6_partB_2.3", spec="Bluetooth Core Specification", section="Vol 6, Part B, 2.3",
         title="Sleep clock accuracy and window widening",
         text=("Each device declares a sleep clock accuracy. The receiver widens its listening window by the combined clock "
               "drift since the last anchor point, so large drift or a long interval with high latency can cause missed events."),
         keywords="sleep clock accuracy window widening drift anchor point missed events deep sleep"),
    dict(chunk_id="core_v6_partA_rf", spec="Bluetooth Core Specification", section="Vol 6, Part A",
         title="Receiver sensitivity and transmit power",
         text=("LE receivers must meet a minimum sensitivity; when received signal strength falls toward that level, packet error "
               "rate rises quickly. Lower transmit power or a weak link therefore increases missed packets."),
         keywords="receiver sensitivity RSSI transmit power packet error rate weak signal PHY"),
]
