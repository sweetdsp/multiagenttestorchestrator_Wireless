"""HCI error code names (Core Spec Vol 1 Part F). Paraphrased names; see KB chunks for clause text."""

HCI_STATUS_NAMES = {
    "0x00": "Success",
    "0x08": "Connection Timeout",
    "0x13": "Remote User Terminated Connection",
    "0x16": "Connection Terminated by Local Host",
    "0x1F": "Unspecified Error",
    "0x22": "LMP Response Timeout / LL Response Timeout",
    "0x28": "Instant Passed",
    "0x3B": "Unacceptable Connection Parameters",
    "0x3D": "Connection Terminated due to MIC Failure",
    "0x3E": "Connection Failed to be Established",
}


def status_name(code: str | None) -> str | None:
    return HCI_STATUS_NAMES.get(code.upper().replace("0X", "0x")) if code else None
