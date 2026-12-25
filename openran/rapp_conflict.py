"""O-RAN Non-RT RIC R1 Interface & rApp Policy Conflict Mitigation Engine (6g v1.3).

Detects direct and indirect RAN parameter conflicts across concurrent rApps
(e.g., Energy Saving cell sleep vs. Mobility Load Balancing or QoS Assurance)
targeting overlapping cells/slices, resolves winners by SMO priority, and emits
a canonical SHA-256 conflict-resolution audit digest.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Sequence


@dataclass(frozen=True)
class RappIntent:
    rapp_id: str
    priority: int  # higher number wins
    target_cell_id: str
    parameter: str  # e.g., tx_power_dbm | cell_sleep | ho_offset_db
    desired_value: str


INDIRECT_CONFLICT_PAIRS = {
    frozenset(("cell_sleep", "tx_power_dbm")): "Energy-saving sleep conflicts with active TX power boost",
    frozenset(("cell_sleep", "ho_offset_db")): "Energy-saving sleep conflicts with mobility handover tuning",
}


def resolve_rapp_conflicts(intents: Sequence[RappIntent]) -> Dict[str, Any]:
    """Detect direct/indirect conflicts across rApp intents and resolve by SMO priority."""
    conflicts: List[Dict[str, Any]] = []
    by_cell: Dict[str, List[RappIntent]] = {}
    for intent in intents:
        by_cell.setdefault(intent.target_cell_id, []).append(intent)

    suppressed: set[tuple[str, str, str]] = set()
    for cell_id, cell_intents in sorted(by_cell.items()):
        for i in range(len(cell_intents)):
            for j in range(i + 1, len(cell_intents)):
                a, b = cell_intents[i], cell_intents[j]
                if a.rapp_id == b.rapp_id:
                    continue
                direct = a.parameter == b.parameter and a.desired_value != b.desired_value
                indirect_reason = INDIRECT_CONFLICT_PAIRS.get(frozenset((a.parameter, b.parameter)))
                if not direct and not indirect_reason:
                    continue

                winner, loser = (a, b) if (a.priority, a.rapp_id) >= (b.priority, b.rapp_id) else (b, a)
                suppressed.add((loser.rapp_id, loser.target_cell_id, loser.parameter))
                conflicts.append(
                    {
                        "cell_id": cell_id,
                        "conflict_type": "DIRECT" if direct else "INDIRECT",
                        "reason": f"Divergent values for {a.parameter}" if direct else indirect_reason,
                        "winner_rapp": winner.rapp_id,
                        "suppressed_rapp": loser.rapp_id,
                    }
                )

    approved = [
        asdict(intent)
        for intent in intents
        if (intent.rapp_id, intent.target_cell_id, intent.parameter) not in suppressed
    ]
    core = {
        "submitted_intents": len(intents),
        "approved_intents": len(approved),
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "approved": approved,
    }
    canonical = json.dumps(core, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {**core, "attestation_sha256": hashlib.sha256(canonical).hexdigest()}
