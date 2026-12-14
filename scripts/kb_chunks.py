"""Public-spec knowledge-base chunks (one JSON per clause).

Verification (design Section 12, item O-1): chunks marked verified=true were checked against the public Bluetooth Core
Specification HTML (bluetooth.com, Core 5.4 / 6.2) and carry `verified_against` and `fidelity` (verbatim = sentences copied
from the clause; checked_paraphrase = condensed but confirmed). chunk_id is a stable key and does NOT always equal the section
number; `section` is authoritative. Chunks with verified=false (RF PHY, IEEE 802.15.2 PTA, A2DP) were not checked.
The GuardrailVerifierAgent quotes only from these chunks, so fixing a chunk here fixes every citation.
"""

CHUNKS = [
    {'chunk_id': 'core_v4_partE_7.8.12',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 4, Part E, 7.8.12',
      'title': 'LE Create Connection command parameters',
      'text': 'LE Create Connection command. Connection_Interval_Min and Connection_Interval_Max: Range 0x0006 to 0x0C80, '
              'Time = N × 1.25 ms, Time Range 7.5 ms to 4 s. Max_Latency: Range 0x0000 to 0x01F3. The Supervision_Timeout '
              'in milliseconds shall be larger than (1 + Max_Latency) × Connection_Interval_Max × 2, where '
              'Connection_Interval_Max is given in milliseconds. Supervision_Timeout: Time = N × 10 ms, Range 0x000A to '
              '0x0C80, Time Range 100 ms to 32 s.',
      'keywords': 'supervision timeout connection interval latency create connection LSTO range minimum 100 ms 7.5 ms',
      'verified': True,
      'verified_against': 'Core 6.2 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': 'Sentences copied from Vol 4 Part E 7.8.12 and its parameter table. The supervision-timeout range is '
                    'confirmed in 7.8.18 and Vol 6 Part B 4.5.2; the 7.8.12 table row itself was truncated in the '
                    'capture.'},
    {'chunk_id': 'core_v4_partE_7.8.18',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 4, Part E, 7.8.18',
      'title': 'LE Connection Update command parameters',
      'text': 'LE Connection Update command. The Supervision_Timeout parameter shall define the link supervision timeout '
              'for the LE link. The Supervision_Timeout in milliseconds shall be larger than (1 + Max_Latency) × '
              'Subrate_Factor × Connection_Interval_Max × 2, where Connection_Interval_Max is given in milliseconds. '
              'Supervision_Timeout: Range 0x000A to 0x0C80, Time = N × 10 ms, Time Range 100 ms to 32 s. Max_Latency: '
              'Range 0x0000 to 0x01F3.',
      'keywords': 'connection update supervision timeout parameters reject unacceptable connection parameters',
      'verified': True,
      'verified_against': 'Core 6.2 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': "Sentences copied from 7.8.18. The earlier draft's claim that the Controller 'shall reject' bad "
                    'parameters is not in this clause and was removed.'},
    {'chunk_id': 'core_v1_partF_0x08',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 1, Part F, 2.8',
      'title': 'Error code 0x08 Connection Timeout',
      'text': 'Connection Timeout (0x08): The Connection Timeout error code indicates that either the link supervision '
              'timeout has expired for a given connection or that the synchronization timeout has expired for a given '
              'broadcast.',
      'keywords': '0x08 connection timeout disconnection complete supervision timeout link loss',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': ''},
    {'chunk_id': 'core_v1_partF_0x3E',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 1, Part F, 2.59',
      'title': 'Error code 0x3E Connection Failed to be Established',
      'text': 'Connection Failed to be Established / Synchronization Timeout (0x3E): The Connection Failed to be '
              'Established / Synchronization Timeout error code indicates that the LL initiated a connection or initiated '
              'synchronization to periodic advertising but the connection has failed to be established or the Link Layer '
              'failed to synchronize with the periodic advertising within 6 periodic advertising events of the first '
              'attempt.',
      'keywords': '0x3E connection failed to be established first connection event initiator',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': ''},
    {'chunk_id': 'core_v1_partF_0x3D',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 1, Part F, 2.58',
      'title': 'Error code 0x3D Connection Terminated due to MIC Failure',
      'text': 'Connection Terminated due to MIC Failure (0x3D): The Connection Terminated Due to MIC Failure error code '
              'indicates that either the connection or the synchronization was terminated because the Message Integrity '
              'Check (MIC) failed on a received packet.',
      'keywords': '0x3D MIC failure encryption nonce packet counter terminated',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': ''},
    {'chunk_id': 'core_v1_partF_0x13',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 1, Part F, 2.19',
      'title': 'Error code 0x13 Remote User Terminated Connection',
      'text': 'Remote User Terminated Connection (0x13): The Remote User Terminated Connection error code indicates that '
              'the user on the remote device either terminated the connection or stopped broadcasting packets.',
      'keywords': '0x13 remote user terminated connection',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': ''},
    {'chunk_id': 'core_v1_partF_0x22',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 1, Part F, 2.34',
      'title': 'Error code 0x22 LMP / LL Response Timeout',
      'text': 'LMP Response Timeout / LL Response Timeout (0x22): The LMP Response Timeout / LL Response Timeout error '
              'code indicates that an LMP transaction failed to respond within the LMP response timeout or an LL '
              'transaction failed to respond within the LL response timeout.',
      'keywords': '0x22 response timeout procedure control link layer',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': "The earlier draft's '40 s' figure is not in this clause and was removed."},
    {'chunk_id': 'core_v1_partF_0x28',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 1, Part F, 2.40',
      'title': 'Error code 0x28 Instant Passed',
      'text': 'Instant Passed (0x28): The Instant Passed error code indicates that an LMP PDU or LL PDU that includes an '
              'instant cannot be performed because the instant when this would have occurred has passed.',
      'keywords': '0x28 instant passed connection update event counter',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': ''},
    {'chunk_id': 'core_v1_partF_0x3B',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 1, Part F, 2.56',
      'title': 'Error code 0x3B Unacceptable Connection Parameters',
      'text': 'Unacceptable Connection Parameters (0x3B): The Unacceptable Connection Parameters error code indicates '
              'that the remote device either terminated the connection or rejected a request because of one or more '
              'unacceptable connection parameters.',
      'keywords': '0x3B unacceptable connection parameters reject',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': ''},
    {'chunk_id': 'core_v1_partF_0x1F',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 1, Part F, 2.31',
      'title': 'Error code 0x1F Unspecified Error',
      'text': 'Unspecified Error (0x1F): The Unspecified Error error code indicates that no other error code specified is '
              'appropriate to use.',
      'keywords': '0x1F unspecified error',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': ''},
    {'chunk_id': 'core_v6_partB_4.5.2',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 6, Part B, 4.5.2',
      'title': 'Supervision timeout',
      'text': 'Upon reception of a valid packet on the ACL, the timer shall be reset. Connection supervision timeout '
              '(connSupervisionTimeout) is a parameter that defines the maximum time between two received Data Channel '
              'PDUs or Connected Isochronous PDUs before the connection is considered lost. The connSupervisionTimeout '
              'shall be a multiple of 10 ms in the range 100 ms to 32.0 s and it shall be larger than (1 + '
              'connPeripheralLatency) × connSubrateFactor × connInterval × 2. If, at any time in Connection State outside '
              'a connection event after the connection has been established, the timer TLLconnSupervision reaches the '
              'connSupervisionTimeout value, the connection shall be considered lost.',
      'keywords': 'supervision timer connSupervisionTimeout missed connection events interval budget link loss',
      'verified': True,
      'verified_against': 'Core 5.4 and 6.2 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': "Sentences copied from Vol 6 Part B 4.5.2. The earlier draft's 'T/I missed events' budget is derived "
                    'arithmetic, not spec text; it stays in the RCA agent, which does not cite it as a quote.'},
    {'chunk_id': 'core_v6_partB_4.5.1',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 6, Part B, 4.5.1',
      'title': 'Connection events',
      'text': 'The Link Layer in the Connection state shall only transmit Data Physical Channel PDUs in connection '
              'events. Each connection event normally contains at least one packet sent by the Central. The Central can, '
              'however, completely fail to transmit in a connection event due to scheduling conflicts or the effect of '
              'the subrate factor, but shall transmit at least one Data Channel PDU within each supervision timeout '
              'period.',
      'keywords': 'connection event peripheral latency skip central transmit anchor point',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': 'Peripheral-latency wording from the earlier draft was not found in 4.5.1 and was removed; the '
                    'latency term appears in the 4.5.2 formula.'},
    {'chunk_id': 'core_v6_partB_4.5.7',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 6, Part B, 5.1.1',
      'title': 'Connection Update procedure',
      'text': 'The Central or Peripheral may update the Link Layer parameters for a connection (connInterval, '
              'connPeripheralLatency, and connSupervisionTimeout). If the Central, the Peripheral, or both do not support '
              'the Connection Parameters Request procedure, then the Central shall send an LL_CONNECTION_UPDATE_IND PDU. '
              'An LL PDU that includes an instant cannot be performed because the instant when this would have occurred '
              'has passed: this is reported as error code Instant Passed (0x28).',
      'keywords': 'connection update instant LL_CONNECTION_UPDATE_IND event counter wrap',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'checked_paraphrase',
      'provenance': 'Real section is 5.1.1 (4.5.7 is Sleep clock accuracy). chunk_id is kept as a stable key. First two '
                    'sentences are verbatim from 5.1.1; the third combines the verbatim 0x28 description from Vol 1 Part '
                    'F 2.40.'},
    {'chunk_id': 'core_v2_partB_8.6.8',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 2, Part B, 2.3 and 8.6.8',
      'title': 'Adapted piconet physical channel (AFH)',
      'text': 'Adapted piconet physical channels can be used for connected devices that have adaptive frequency hopping '
              '(AFH) enabled. The adapted piconet physical channel may be based on less than the full 79 frequencies of '
              'the basic piconet physical channel.',
      'keywords': 'adaptive frequency hopping AFH channel map wifi 2.4 GHz coexistence avoid',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': "Vol 2 Part B 8.6.8 exists and is titled 'Channel classification and channel map selection'; the "
                    'quoted AFH text is from 2.3. The earlier Wi-Fi-avoidance claims are not spec text and were removed.'},
    {'chunk_id': 'coex_pta_overview',
      'spec': 'IEEE 802.15.2 (coexistence recommended practice) concepts',
      'section': 'PTA',
      'title': 'Packet traffic arbitration between Bluetooth and Wi-Fi',
      'text': 'Packet Traffic Arbitration (PTA): when Bluetooth and Wi-Fi share one antenna or the 2.4 GHz band, an '
              "arbiter grants or denies each radio's transmit request by priority. Frequent denials of Bluetooth requests "
              'while Wi-Fi transmits starve Bluetooth links, causing missed connection events, retransmissions and audio '
              'glitches.',
      'keywords': 'PTA packet traffic arbitration wifi bluetooth grant deny priority coexistence denials starve glitch '
                  'a2dp',
      'verified': False,
      'verified_against': '',
      'fidelity': 'unverified',
      'provenance': 'Not a Bluetooth Core clause: general IEEE 802.15.2 coexistence concept. Not checked against that '
                    'standard.'},
    {'chunk_id': 'core_v2_partB_4.4',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 2, Part B, 6.5.2 and 6.5.3',
      'title': 'SCO and eSCO retransmission',
      'text': 'The HV packets do not include a MIC or CRC and shall not be retransmitted. The eSCO packets include a CRC '
              'and retransmission may be applied if no acknowledgment of proper reception is received within the '
              'retransmission window.',
      'keywords': 'SCO eSCO retransmission window interference throughput retransmission spike',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': 'Real sections are 6.5.2 (SCO) and 6.5.3 (eSCO); chunk_id kept as a stable key.'},
    {'chunk_id': 'a2dp_v1.3_sbc_streaming',
      'spec': 'Advanced Audio Distribution Profile',
      'section': 'Streaming',
      'title': 'A2DP streaming and SBC frame pacing',
      'text': 'A2DP source sends SBC audio frames over an L2CAP streaming channel at the rate the sink consumes them. If '
              'frame delivery stalls longer than the sink buffer, the sink underruns and the user hears a glitch.',
      'keywords': 'A2DP SBC streaming frame pacing underrun glitch sink buffer audio',
      'verified': False,
      'verified_against': '',
      'fidelity': 'unverified',
      'provenance': 'A2DP profile specification was not retrieved; claims unchecked.'},
    {'chunk_id': 'core_v3_partF_3.2.9',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 3, Part F, 3.2.9',
      'title': 'Long attribute values',
      'text': 'To write the entire value of an attribute larger than (ATT_MTU-3) octets, the ATT_PREPARE_WRITE_REQ and '
              'ATT_EXECUTE_WRITE_REQ PDUs are used. The maximum length of an attribute value shall be 512 octets.',
      'keywords': 'ATT attribute value maximum length 512 octets write request buffer allocation',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': "The earlier draft's server-buffer sentence is not spec text and was removed."},
    {'chunk_id': 'core_v3_partF_3.2.8',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 3, Part F, 3.2.8 and Vol 3, Part G, 5.2.1',
      'title': 'ATT_MTU',
      'text': 'ATT_MTU is defined as the maximum size of any packet sent between a client and a server. A higher layer '
              'specification defines the default ATT_MTU value. Both GATT Client and GATT Server implementations shall '
              'support an ATT_MTU not less than the default value. The default ATT_MTU value for LE is 23.',
      'keywords': 'ATT MTU 23 exchange MTU buffer size negotiated PDU',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'checked_paraphrase',
      'provenance': 'Default value 23 is from Vol 3 Part G Table 5.1, not Part F 3.2.8 as the earlier draft implied; last '
                    'sentence condenses that table.'},
    {'chunk_id': 'core_v3_partF_3.4.6',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 3, Part F, 3.4.6',
      'title': 'Queued writes',
      'text': 'A server may limit the number of prepared writes that it can queue. A higher layer specification should '
              'define this limit. If the server does not have sufficient space to queue this request then an '
              'ATT_ERROR_RSP PDU shall be sent with the Error Code parameter set to Prepare Queue Full (0x09).',
      'keywords': 'prepare write execute write queue full offset ATT long write',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': 'Sentence 1-2 from 3.4.6.1 intro; sentence 3 from the ATT_PREPARE_WRITE_REQ error handling.'},
    {'chunk_id': 'core_v3_partG_4.8',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 3, Part G, 4.9 and 4.10',
      'title': 'Characteristic value write and notification',
      'text': 'Write Without Response only writes the first (ATT_MTU – 3) octets of a Characteristic Value. '
              'Characteristic Value Notification is used to notify a client of the value of a Characteristic Value from a '
              'server without expecting any Attribute Protocol layer acknowledgment that the notification was '
              'successfully received.',
      'keywords': 'GATT characteristic write request command notification server ATT_MTU',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': 'Real sections are 4.9 (write) and 4.10 (notification); 4.8 is Characteristic Value Read. chunk_id '
                    'kept as a stable key.'},
    {'chunk_id': 'core_v3_partH_3.5',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 3, Part H, 3.5.3',
      'title': 'SMP Pairing Confirm',
      'text': 'The Pairing Confirm command is used by both devices to send the confirm value to the peer device. The '
              'initiating device starts key generation by sending the Pairing Confirm command to the responding device.',
      'keywords': 'SMP pairing confirm key generation MIC nonce packet counter encryption',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': "The earlier draft's MIC and packet-counter sentence is link-layer encryption, not SMP, and was "
                    'removed.'},
    {'chunk_id': 'core_v4_partA_h4',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 4, Part A, 2-4',
      'title': 'HCI UART transport layer',
      'text': 'The HCI packet indicator shall be sent immediately before the HCI packet. Flow control with RTS/CTS is '
              'used to prevent temporary UART buffer overrun. A loss of synchronization means that an incorrect HCI '
              'packet indicator has been detected, or that the length field in an HCI packet is out of range.',
      'keywords': 'HCI UART transport H4 flow control RTS CTS overrun packet indicator',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': ''},
    {'chunk_id': 'core_v4_partE_4.1',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 4, Part E, 4.1 and 7.7.19',
      'title': 'Host to Controller data flow control',
      'text': "Two methods of data flow control are defined: 'packet-based' flow control and 'data-block-based' flow "
              'control, known as buffer management. The Number Of Completed Packets event is used by the Controller to '
              'indicate to the Host how many HCI Data packets have been completed for each Connection_Handle since the '
              'previous time this event was sent.',
      'keywords': 'ACL data flow control credits buffers number of completed packets host controller',
      'verified': True,
      'verified_against': 'Core 6.2 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': ''},
    {'chunk_id': 'core_v6_partB_2.3',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 6, Part B, 4.2.4 and 4.5.7',
      'title': 'Sleep clock accuracy and window widening',
      'text': 'Because of sleep clock accuracies, there is uncertainty in the Peripheral of the exact timing of the '
              "Central's anchor point. The recipient shall therefore adjust its listening time to allow for this "
              'uncertainty. The increase in listening time is called the window widening.',
      'keywords': 'sleep clock accuracy window widening drift anchor point missed events deep sleep',
      'verified': True,
      'verified_against': 'Core 5.4 HTML (bluetooth.com)',
      'fidelity': 'verbatim',
      'provenance': 'Real sections are 4.5.7 and 4.2.4 (2.3 is Advertising physical channel PDU). chunk_id is kept as a '
                    'stable key.'},
    {'chunk_id': 'core_v6_partA_rf',
      'spec': 'Bluetooth Core Specification',
      'section': 'Vol 6, Part A',
      'title': 'Receiver sensitivity and transmit power',
      'text': 'LE receivers must meet a minimum sensitivity; when received signal strength falls toward that level, '
              'packet error rate rises quickly. Lower transmit power or a weak link therefore increases missed packets.',
      'keywords': 'receiver sensitivity RSSI transmit power packet error rate weak signal PHY',
      'verified': False,
      'verified_against': '',
      'fidelity': 'unverified',
      'provenance': 'Vol 6 Part A (RF PHY) page could not be retrieved; receiver-sensitivity claims are unchecked.'},
]
