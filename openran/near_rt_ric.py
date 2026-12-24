"""
O-RAN WG3 Near-RT RIC Platform with Conflict Mitigation & WG11 Zero-Trust Gate.

Orchestrates registered xApps across incoming E2SM-KPM indications, resolves
conflicting E2SM-RC control intents targeting the same E2 node/cell by priority,
enforces O-RAN WG11 zero-trust guardrails, and commits SHA-256 audited controls.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from openran.e2 import E2NodeSimulator
from openran.models import CellMetricsKPM, E2ControlAction, O1Alarm
from openran.sdl import SharedDataLayer
from openran.security_wg11 import Wg11SecurityGuard
from openran.xapps import (
    AnomalySecurityXApp,
    EnergySleepXApp,
    IsacSensingXApp,
    MobilityHandoverXApp,
    SliceSlaXApp,
    TrafficSteeringXApp,
    XApp,
)


class ConflictMitigator:
    """Resolves competing E2SM-RC control actions targeting the same E2 node."""

    def resolve(
        self, candidates: List[E2ControlAction]
    ) -> Tuple[List[E2ControlAction], List[Dict[str, Any]]]:
        by_node: Dict[str, List[E2ControlAction]] = {}
        for act in candidates:
            by_node.setdefault(act.node_id, []).append(act)

        winners: List[E2ControlAction] = []
        conflicts: List[Dict[str, Any]] = []

        for node_id, group in by_node.items():
            ordered = sorted(group, key=lambda a: (-a.priority, a.control_id))
            winner = ordered[0]
            winners.append(winner)
            for loser in ordered[1:]:
                conflicts.append(
                    {
                        "node_id": node_id,
                        "winner_control_id": winner.control_id,
                        "winner_xapp": winner.xapp_name,
                        "winner_action": winner.action_type,
                        "suppressed_control_id": loser.control_id,
                        "suppressed_xapp": loser.xapp_name,
                        "suppressed_action": loser.action_type,
                        "reason": (
                            f"Priority conflict resolved: {winner.xapp_name} (prio={winner.priority}) "
                            f"superseded {loser.xapp_name} (prio={loser.priority})."
                        ),
                    }
                )
        return winners, conflicts


class NearRtRic:
    """O-RAN Near-RT RIC runtime (10ms-1s control loop)."""

    def __init__(
        self,
        sdl: SharedDataLayer,
        e2_sim: E2NodeSimulator,
        *,
        wg11: Optional[Wg11SecurityGuard] = None,
        xapps: Optional[List[XApp]] = None,
    ) -> None:
        self.sdl = sdl
        self.e2_sim = e2_sim
        self.wg11 = wg11 or Wg11SecurityGuard()
        self.mitigator = ConflictMitigator()
        self.xapps: List[XApp] = xapps or [
            AnomalySecurityXApp(),
            SliceSlaXApp(),
            IsacSensingXApp(),
            MobilityHandoverXApp(),
            TrafficSteeringXApp(),
            EnergySleepXApp(),
        ]
        self.conflict_history: List[Dict[str, Any]] = []

    def list_xapps(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": x.name,
                "priority": x.priority,
                "capabilities": sorted(self.wg11.capabilities.get(x.name, set())),
            }
            for x in self.xapps
        ]

    def run_control_tick(self, kpms: Optional[List[CellMetricsKPM]] = None) -> Dict[str, Any]:
        """Run one Near-RT RIC cycle: ingest KPM -> run xApps -> mitigate -> WG11 -> apply RC."""
        indications = kpms if kpms is not None else self.e2_sim.emit_kpm_indications()
        nodes = self.sdl.list_nodes()
        policies = self.sdl.list_policies()

        proposed: List[E2ControlAction] = []
        alarms: List[O1Alarm] = []
        for xapp in self.xapps:
            x_actions, x_alarms = xapp.evaluate(indications, nodes, policies)
            proposed.extend(x_actions)
            alarms.extend(x_alarms)

        for alarm in alarms:
            self.sdl.record_alarm(alarm)

        winners, conflicts = self.mitigator.resolve(proposed)
        self.conflict_history.extend(conflicts)

        # Record suppressed conflicts in audit trail
        suppressed_ids = {c["suppressed_control_id"] for c in conflicts}
        for act in proposed:
            if act.control_id in suppressed_ids:
                self.sdl.record_control(act, status="suppressed_conflict")

        applied: List[Dict[str, Any]] = []
        blocked: List[Dict[str, Any]] = []

        # Determine sector min-active override from A1 EnergySaving policy if present
        min_active = None
        for p in policies:
            if p.policy_type_id == "ORAN_EnergySaving_1.0" and p.enforced:
                if "min_active_cells_per_sector" in p.statement:
                    min_active = int(p.statement["min_active_cells_per_sector"])

        for act in winners:
            current_nodes = self.sdl.list_nodes()
            decision = self.wg11.authorize(act, current_nodes, min_active_override=min_active)
            if not decision.allowed:
                rec = self.sdl.record_control(act, status="blocked_wg11")
                rec["wg11_reason"] = decision.reason
                blocked.append(rec)
                continue
            self.e2_sim.apply_control(act)
            applied.append(self.sdl.record_control(act, status="applied"))

        return {
            "indications_processed": len(indications),
            "proposed_controls": len(proposed),
            "applied_controls": applied,
            "blocked_controls": blocked,
            "conflicts_resolved": conflicts,
            "alarms_raised": [a.to_dict() for a in alarms],
        }
