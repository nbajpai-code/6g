"""
O-RAN WG3 E2AP v3.0 Deterministic Wire Framing Codec.

Provides length-prefixed binary framing with CRC32 integrity verification and
optional O-RAN WG11 HMAC-SHA256 authentication for:
- E2SetupRequest (Procedure Code 1)
- RICIndication (Procedure Code 5 — E2SM-KPM v3.0 / E2SM-ISAC)
- RICControlRequest (Procedure Code 4 — E2SM-RC)
- RICControlAcknowledge (Procedure Code 4)

Wire Frame Layout (Big-Endian):
  [4 bytes MAGIC "E2AP"] [4 bytes payload_len] [payload_len bytes canonical JSON] [4 bytes CRC32]
"""

from __future__ import annotations

import json
import struct
from typing import Any, Dict, Optional
import zlib

from openran.models import CellMetricsKPM, E2ControlAction, E2Node, utc_now_iso
from openran.security_wg11 import sign_ric_message, verify_ric_message

E2AP_MAGIC = b"E2AP"
E2AP_VERSION = "3.0"

PROCEDURE_CODES: Dict[str, int] = {
    "E2SetupRequest": 1,
    "RICControlRequest": 4,
    "RICControlAcknowledge": 4,
    "RICIndication": 5,
}


class E2apFrameError(ValueError):
    """Raised when an E2AP wire frame fails framing, checksum, schema, or WG11 HMAC validation."""


def encode_e2ap_pdu(pdu: Dict[str, Any], *, shared_secret: Optional[str] = None) -> bytes:
    """Serialize an E2AP PDU dictionary into a CRC32-protected binary E2AP wire frame."""
    msg_type = pdu.get("message_type")
    if msg_type not in PROCEDURE_CODES:
        raise E2apFrameError(
            f"Unsupported E2AP message_type '{msg_type}'. Valid: {sorted(PROCEDURE_CODES)}"
        )

    envelope: Dict[str, Any] = {
        "e2ap_version": pdu.get("e2ap_version", E2AP_VERSION),
        "procedure_code": PROCEDURE_CODES[msg_type],
        "message_type": msg_type,
        "timestamp": pdu.get("timestamp", utc_now_iso()),
        "body": pdu.get("body", {}),
    }
    if shared_secret is not None:
        body_bytes = json.dumps(envelope["body"], sort_keys=True, separators=(",", ":")).encode("utf-8")
        envelope["wg11_hmac"] = sign_ric_message(body_bytes, shared_secret)

    payload = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode("utf-8")
    crc = zlib.crc32(payload) & 0xFFFFFFFF
    return E2AP_MAGIC + struct.pack(">I", len(payload)) + payload + struct.pack(">I", crc)


def decode_e2ap_pdu(frame: bytes, *, shared_secret: Optional[str] = None) -> Dict[str, Any]:
    """Decode and validate an E2AP binary wire frame (magic, length, CRC32, optional WG11 HMAC)."""
    if len(frame) < 12:
        raise E2apFrameError("Truncated E2AP frame: fewer than 12 bytes.")
    if frame[:4] != E2AP_MAGIC:
        raise E2apFrameError(f"Invalid E2AP magic header: {frame[:4]!r}")

    (payload_len,) = struct.unpack(">I", frame[4:8])
    expected_total = 8 + payload_len + 4
    if len(frame) != expected_total:
        raise E2apFrameError(
            f"E2AP frame length mismatch: header declares {payload_len} payload bytes "
            f"(expected {expected_total} total), got {len(frame)}."
        )

    payload = frame[8 : 8 + payload_len]
    (declared_crc,) = struct.unpack(">I", frame[8 + payload_len :])
    computed_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if declared_crc != computed_crc:
        raise E2apFrameError(
            f"E2AP CRC32 mismatch: declared 0x{declared_crc:08x} != computed 0x{computed_crc:08x}."
        )

    try:
        envelope = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise E2apFrameError(f"Invalid E2AP JSON payload: {exc}") from exc

    msg_type = envelope.get("message_type")
    if msg_type not in PROCEDURE_CODES:
        raise E2apFrameError(f"Unknown decoded E2AP message_type '{msg_type}'.")

    if shared_secret is not None:
        sig = envelope.get("wg11_hmac")
        if not isinstance(sig, str):
            raise E2apFrameError("Missing required wg11_hmac signature on E2AP PDU.")
        body_bytes = json.dumps(envelope.get("body", {}), sort_keys=True, separators=(",", ":")).encode("utf-8")
        if not verify_ric_message(body_bytes, sig, shared_secret):
            raise E2apFrameError("WG11 HMAC-SHA256 verification failed for E2AP PDU.")

    return envelope


def build_e2_setup_pdu(node: E2Node) -> Dict[str, Any]:
    return {
        "e2ap_version": E2AP_VERSION,
        "message_type": "E2SetupRequest",
        "body": {
            "global_e2_node_id": node.node_id,
            "ran_function": node.ran_function,
            "cell_id": node.cell_id,
            "sector_id": node.sector_id,
            "band": node.band,
            "freq_ghz": node.freq_ghz,
            "bandwidth_mhz": node.bandwidth_mhz,
            "split_option": node.split_option,
            "ran_functions_supported": ["E2SM-KPM-v3.0", "E2SM-RC-v2.0", "E2SM-ISAC-Rel20"],
        },
    }


def build_ric_indication_pdu(kpm: CellMetricsKPM) -> Dict[str, Any]:
    return {
        "e2ap_version": E2AP_VERSION,
        "message_type": "RICIndication",
        "body": kpm.to_dict(),
    }


def build_ric_control_pdu(action: E2ControlAction) -> Dict[str, Any]:
    return {
        "e2ap_version": E2AP_VERSION,
        "message_type": "RICControlRequest",
        "body": action.to_dict(),
    }


def build_ric_control_ack_pdu(control_id: str, node_id: str, status: str) -> Dict[str, Any]:
    return {
        "e2ap_version": E2AP_VERSION,
        "message_type": "RICControlAcknowledge",
        "body": {
            "control_id": control_id,
            "node_id": node_id,
            "outcome": status,
        },
    }
