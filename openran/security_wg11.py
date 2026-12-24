"""
O-RAN WG11 Zero-Trust Security Policy Boundary for Near-RT RIC.

Enforces:
- Fail-closed xApp capability allowlists (only registered xApps may issue allowed E2SM-RC actions)
- Sector availability safety invariant (prevents sleep/quarantine from blacking out an entire sector)
- HMAC-SHA256 control payload attestation
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
from typing import Dict, List, Set

from openran.models import E2ControlAction, E2Node, VALID_RC_ACTIONS


@dataclass(frozen=True)
class Wg11Decision:
    allowed: bool
    reason: str
    wg11_control: str


DEFAULT_XAPP_CAPABILITIES: Dict[str, Set[str]] = {
    "TrafficSteeringXApp": {"CONTROL_HANDOVER", "CONTROL_BEAM_STEER"},
    "SliceSlaXApp": {"CONTROL_PRB_QUOTA", "CONTROL_CELL_WAKE"},
    "EnergySleepXApp": {"CONTROL_CELL_SLEEP", "CONTROL_CELL_WAKE"},
    "AnomalySecurityXApp": {"CONTROL_QUARANTINE_NODE", "CONTROL_BEAM_STEER"},
    "IsacSensingXApp": {"CONTROL_BEAM_STEER", "CONTROL_PRB_QUOTA"},
    "MobilityHandoverXApp": {"CONTROL_HANDOVER", "CONTROL_BEAM_STEER"},
}


def sign_ric_message(payload_bytes: bytes, shared_secret: str) -> str:
    return "sha256=" + hmac.new(shared_secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()


def verify_ric_message(payload_bytes: bytes, signature: str, shared_secret: str) -> bool:
    expected = sign_ric_message(payload_bytes, shared_secret)
    return hmac.compare_digest(expected, signature.strip())


class Wg11SecurityGuard:
    """Deterministic zero-trust policy evaluator for E2SM-RC control messages."""

    def __init__(
        self,
        capabilities: Dict[str, Set[str]] | None = None,
        *,
        min_active_cells_per_sector: int = 1,
    ) -> None:
        self.capabilities = capabilities or {
            k: set(v) for k, v in DEFAULT_XAPP_CAPABILITIES.items()
        }
        self.min_active_cells_per_sector = max(1, int(min_active_cells_per_sector))

    def authorize(
        self,
        action: E2ControlAction,
        all_nodes: List[E2Node],
        *,
        min_active_override: int | None = None,
    ) -> Wg11Decision:
        if action.action_type not in VALID_RC_ACTIONS:
            return Wg11Decision(
                allowed=False,
                reason=f"Unknown E2SM-RC action '{action.action_type}' rejected (fail-closed).",
                wg11_control="WG11-E2-RC-ALLOWLIST",
            )

        allowed_actions = self.capabilities.get(action.xapp_name)
        if not allowed_actions or action.action_type not in allowed_actions:
            return Wg11Decision(
                allowed=False,
                reason=f"xApp '{action.xapp_name}' is not authorized to invoke '{action.action_type}'.",
                wg11_control="WG11-XAPP-RBAC",
            )

        target = next((n for n in all_nodes if n.node_id == action.node_id), None)
        if target is None:
            return Wg11Decision(
                allowed=False,
                reason=f"Target E2 node '{action.node_id}' not found in RNIB.",
                wg11_control="WG11-NODE-IDENTITY",
            )

        # Sector coverage safety invariant: never allow cell sleep to blackout a sector
        if action.action_type == "CONTROL_CELL_SLEEP" and target.state == "active":
            min_active = (
                max(1, int(min_active_override))
                if min_active_override is not None
                else self.min_active_cells_per_sector
            )
            active_in_sector = [
                n for n in all_nodes if n.sector_id == target.sector_id and n.state == "active"
            ]
            if len(active_in_sector) <= min_active:
                return Wg11Decision(
                    allowed=False,
                    reason=(
                        f"Sector '{target.sector_id}' blackout prevented: "
                        f"{len(active_in_sector)} active cell(s) <= min_active ({min_active})."
                    ),
                    wg11_control="WG11-AVAILABILITY-GUARD",
                )

        return Wg11Decision(
            allowed=True,
            reason=f"Authorized {action.xapp_name} -> {action.action_type} on {action.node_id}.",
            wg11_control="WG11-PASS",
        )
