"""
O-RAN Near-RT RIC xApps (10ms-1s Control Loop):
- TrafficSteeringXApp: E2SM-RC handover load-balancing under PRB congestion
- SliceSlaXApp: 6G HRLLC (<1ms) & ISAC dynamic PRB slice quota controller
- EnergySleepXApp: A1-guided deep cell sleep during off-peak valleys
- AnomalySecurityXApp: O-RAN WG11 RF jamming / rogue-gNB detector & quarantine
"""

from __future__ import annotations

from typing import Dict, List, Protocol, Tuple
import uuid

from openran.models import A1Policy, CellMetricsKPM, E2ControlAction, E2Node, O1Alarm


class XApp(Protocol):
    name: str
    priority: int

    def evaluate(
        self,
        kpms: List[CellMetricsKPM],
        nodes: List[E2Node],
        policies: List[A1Policy],
    ) -> Tuple[List[E2ControlAction], List[O1Alarm]]: ...


def _latest_policy_stmt(policies: List[A1Policy], policy_type_id: str, defaults: Dict[str, float]) -> Dict[str, float]:
    out = dict(defaults)
    for p in policies:
        if p.policy_type_id == policy_type_id and p.enforced:
            for k, v in p.statement.items():
                if isinstance(v, (int, float)):
                    out[k] = float(v)
    return out


class TrafficSteeringXApp:
    """Balances congested cells via E2SM-RC handover to lower-load sector neighbors."""

    name = "TrafficSteeringXApp"
    priority = 60

    def evaluate(
        self, kpms: List[CellMetricsKPM], nodes: List[E2Node], policies: List[A1Policy]
    ) -> Tuple[List[E2ControlAction], List[O1Alarm]]:
        stmt = _latest_policy_stmt(
            policies, "ORAN_TrafficSteering_2.0", {"prb_high_threshold_pct": 80.0}
        )
        threshold = stmt["prb_high_threshold_pct"]
        kpm_by_node = {k.node_id: k for k in kpms}
        active_nodes = [n for n in nodes if n.state == "active"]
        actions: List[E2ControlAction] = []

        for kpm in kpms:
            if kpm.rru_prb_tot_dl_pct < threshold:
                continue
            neighbors = [
                n
                for n in active_nodes
                if n.sector_id == kpm.sector_id
                and n.node_id != kpm.node_id
                and kpm_by_node.get(n.node_id) is not None
                and kpm_by_node[n.node_id].rru_prb_tot_dl_pct < threshold - 15.0
            ]
            if not neighbors:
                continue
            best = min(neighbors, key=lambda n: kpm_by_node[n.node_id].rru_prb_tot_dl_pct)
            actions.append(
                E2ControlAction(
                    control_id=f"RC-TS-{uuid.uuid4().hex[:6].upper()}",
                    xapp_name=self.name,
                    node_id=kpm.node_id,
                    cell_id=kpm.cell_id,
                    action_type="CONTROL_HANDOVER",
                    parameters={"offload_prb_pct": 22.0, "target_node_id": best.node_id},
                    priority=self.priority,
                    reason=(
                        f"PRB {kpm.rru_prb_tot_dl_pct:.1f}% >= {threshold:.1f}%; "
                        f"steering UEs to {best.node_id} ({best.band})."
                    ),
                )
            )
        return actions, []


class SliceSlaXApp:
    """Protects 6G HRLLC (<1ms) & ISAC slice SLAs via dynamic E2SM-RC PRB quota adjustment."""

    name = "SliceSlaXApp"
    priority = 85

    def evaluate(
        self, kpms: List[CellMetricsKPM], nodes: List[E2Node], policies: List[A1Policy]
    ) -> Tuple[List[E2ControlAction], List[O1Alarm]]:
        stmt = _latest_policy_stmt(
            policies,
            "ORAN_SliceSLA_6G_1.0",
            {"hrllc_max_latency_ms": 1.0, "hrllc_min_prb_pct": 35.0, "isac_min_prb_pct": 20.0},
        )
        max_lat = stmt["hrllc_max_latency_ms"]
        node_map = {n.node_id: n for n in nodes}
        actions: List[E2ControlAction] = []
        alarms: List[O1Alarm] = []

        for kpm in kpms:
            node = node_map.get(kpm.node_id)
            if not node or node.state != "active" or node.band not in ("FR3", "SubTHz"):
                continue
            if kpm.hrllc_latency_ms > max_lat and kpm.sinr_db > 5.0:
                new_hrllc = min(65.0, max(stmt["hrllc_min_prb_pct"], float(node.slice_quotas.get("HRLLC", 35.0)) + 20.0))
                new_isac = float(stmt["isac_min_prb_pct"])
                new_embb = round(max(10.0, 100.0 - new_hrllc - new_isac), 2)
                total = new_hrllc + new_isac + new_embb
                quotas = {
                    "HRLLC": round(new_hrllc * 100.0 / total, 2),
                    "ISAC": round(new_isac * 100.0 / total, 2),
                    "eMBB": round(new_embb * 100.0 / total, 2),
                }
                actions.append(
                    E2ControlAction(
                        control_id=f"RC-SL-{uuid.uuid4().hex[:6].upper()}",
                        xapp_name=self.name,
                        node_id=kpm.node_id,
                        cell_id=kpm.cell_id,
                        action_type="CONTROL_PRB_QUOTA",
                        parameters={"slice_quotas": quotas},
                        priority=self.priority,
                        reason=f"6G HRLLC latency {kpm.hrllc_latency_ms:.2f}ms > {max_lat:.2f}ms SLA; boosted HRLLC PRB quota.",
                    )
                )
                alarms.append(
                    O1Alarm(
                        alarm_id=f"ALM-SLA-{uuid.uuid4().hex[:6].upper()}",
                        source_node_id=kpm.node_id,
                        severity="MAJOR",
                        alarm_type="HRLLC_SLA_EXCURSION",
                        description=f"HRLLC latency {kpm.hrllc_latency_ms:.2f}ms exceeded {max_lat:.2f}ms target on {kpm.cell_id}.",
                    )
                )
        return actions, alarms


class EnergySleepXApp:
    """Puts lightly loaded capacity layers (FR3/SubTHz) to sleep during traffic valleys."""

    name = "EnergySleepXApp"
    priority = 40

    def evaluate(
        self, kpms: List[CellMetricsKPM], nodes: List[E2Node], policies: List[A1Policy]
    ) -> Tuple[List[E2ControlAction], List[O1Alarm]]:
        stmt = _latest_policy_stmt(
            policies,
            "ORAN_EnergySaving_1.0",
            {"prb_sleep_threshold_pct": 18.0, "min_active_cells_per_sector": 1.0},
        )
        sleep_thresh = stmt["prb_sleep_threshold_pct"]
        node_map = {n.node_id: n for n in nodes}
        actions: List[E2ControlAction] = []

        for kpm in kpms:
            node = node_map.get(kpm.node_id)
            if not node or node.state != "active":
                continue
            # Keep FR1 macro coverage anchor awake; sleep capacity layers during low load
            if node.band in ("FR3", "SubTHz") and kpm.rru_prb_tot_dl_pct <= sleep_thresh:
                actions.append(
                    E2ControlAction(
                        control_id=f"RC-ES-{uuid.uuid4().hex[:6].upper()}",
                        xapp_name=self.name,
                        node_id=kpm.node_id,
                        cell_id=kpm.cell_id,
                        action_type="CONTROL_CELL_SLEEP",
                        parameters={"sleep_mode": "deep_sleep_rf_off"},
                        priority=self.priority,
                        reason=f"Capacity cell PRB {kpm.rru_prb_tot_dl_pct:.1f}% <= {sleep_thresh:.1f}%; entering deep sleep.",
                    )
                )
        return actions, []


class AnomalySecurityXApp:
    """O-RAN WG11 zero-trust RF jamming & rogue-gNB anomaly detector."""

    name = "AnomalySecurityXApp"
    priority = 95

    def evaluate(
        self, kpms: List[CellMetricsKPM], nodes: List[E2Node], policies: List[A1Policy]
    ) -> Tuple[List[E2ControlAction], List[O1Alarm]]:
        node_map = {n.node_id: n for n in nodes}
        actions: List[E2ControlAction] = []
        alarms: List[O1Alarm] = []

        for kpm in kpms:
            node = node_map.get(kpm.node_id)
            if not node or node.state == "quarantined":
                continue
            if kpm.sinr_db < 0.0 and kpm.handover_failure_rate_pct >= 15.0:
                actions.append(
                    E2ControlAction(
                        control_id=f"RC-SEC-{uuid.uuid4().hex[:6].upper()}",
                        xapp_name=self.name,
                        node_id=kpm.node_id,
                        cell_id=kpm.cell_id,
                        action_type="CONTROL_QUARANTINE_NODE",
                        parameters={"reason": "suspected_rf_jamming_or_rogue_gnb"},
                        priority=self.priority,
                        reason=(
                            f"WG11 Security Alert: SINR={kpm.sinr_db:.1f}dB, "
                            f"HO failure={kpm.handover_failure_rate_pct:.1f}% -> quarantining {kpm.node_id}."
                        ),
                    )
                )
                alarms.append(
                    O1Alarm(
                        alarm_id=f"ALM-SEC-{uuid.uuid4().hex[:6].upper()}",
                        source_node_id=kpm.node_id,
                        severity="CRITICAL",
                        alarm_type="WG11_RF_JAMMING_DETECTED",
                        description=(
                            f"Suspected RF jamming/rogue gNB on {kpm.cell_id} "
                            f"(SINR {kpm.sinr_db:.1f} dB, HO fail {kpm.handover_failure_rate_pct:.1f}%)."
                        ),
                    )
                )
        return actions, alarms


class IsacSensingXApp:
    """3GPP Rel-20 6G ISAC radar-sensing obstruction detector & Sub-THz beam re-steering xApp."""

    name = "IsacSensingXApp"
    priority = 80

    def evaluate(
        self, kpms: List[CellMetricsKPM], nodes: List[E2Node], policies: List[A1Policy]
    ) -> Tuple[List[E2ControlAction], List[O1Alarm]]:
        stmt = _latest_policy_stmt(
            policies,
            "ORAN_IsacSensing_6G_1.0",
            {"max_sensing_error_cm": 5.0, "beam_resteer_enabled": 1.0},
        )
        max_err_cm = stmt["max_sensing_error_cm"]
        if stmt.get("beam_resteer_enabled", 1.0) <= 0.0:
            return [], []

        node_map = {n.node_id: n for n in nodes}
        actions: List[E2ControlAction] = []
        alarms: List[O1Alarm] = []

        for kpm in kpms:
            node = node_map.get(kpm.node_id)
            if not node or node.state != "active" or node.band != "SubTHz":
                continue
            if kpm.isac_sensing_accuracy_cm > max_err_cm:
                actions.append(
                    E2ControlAction(
                        control_id=f"RC-ISAC-{uuid.uuid4().hex[:6].upper()}",
                        xapp_name=self.name,
                        node_id=kpm.node_id,
                        cell_id=kpm.cell_id,
                        action_type="CONTROL_BEAM_STEER",
                        parameters={
                            "beam_azimuth_delta_deg": 18.0,
                            "beam_elevation_delta_deg": 4.5,
                            "sensing_mode": "monostatic",
                            "detected_rcs_dbm2": kpm.isac_rcs_dbm2,
                            "target_velocity_mps": kpm.isac_target_velocity_mps,
                        },
                        priority=self.priority,
                        reason=(
                            f"3GPP Rel-20 ISAC accuracy degraded to {kpm.isac_sensing_accuracy_cm:.1f}cm "
                            f"(> {max_err_cm:.1f}cm, RCS={kpm.isac_rcs_dbm2:.1f}dBsm); re-steering Sub-THz beam."
                        ),
                    )
                )
                alarms.append(
                    O1Alarm(
                        alarm_id=f"ALM-ISAC-{uuid.uuid4().hex[:6].upper()}",
                        source_node_id=kpm.node_id,
                        severity="MINOR",
                        alarm_type="ISAC_BEAM_OBSTRUCTION",
                        description=(
                            f"ISAC obstruction detected on {kpm.cell_id} "
                            f"(accuracy {kpm.isac_sensing_accuracy_cm:.1f} cm, velocity {kpm.isac_target_velocity_mps:.1f} m/s)."
                        ),
                    )
                )
        return actions, alarms


class MobilityHandoverXApp:
    """High-velocity UE mobility optimizer tuning A3 offset / TTT when HO failures spike without jamming."""

    name = "MobilityHandoverXApp"
    priority = 65

    def evaluate(
        self, kpms: List[CellMetricsKPM], nodes: List[E2Node], policies: List[A1Policy]
    ) -> Tuple[List[E2ControlAction], List[O1Alarm]]:
        node_map = {n.node_id: n for n in nodes}
        actions: List[E2ControlAction] = []

        for kpm in kpms:
            node = node_map.get(kpm.node_id)
            if not node or node.state != "active":
                continue
            # Positive SINR separates real high-speed mobility HO drops from WG11 RF jamming
            if kpm.handover_failure_rate_pct >= 5.0 and kpm.sinr_db >= 5.0:
                actions.append(
                    E2ControlAction(
                        control_id=f"RC-MOB-{uuid.uuid4().hex[:6].upper()}",
                        xapp_name=self.name,
                        node_id=kpm.node_id,
                        cell_id=kpm.cell_id,
                        action_type="CONTROL_HANDOVER",
                        parameters={
                            "offload_prb_pct": 0.0,
                            "a3_offset_db": -1.5,
                            "time_to_trigger_ms": 40,
                            "estimated_ue_velocity_mps": kpm.isac_target_velocity_mps,
                        },
                        priority=self.priority,
                        reason=(
                            f"HO failure rate {kpm.handover_failure_rate_pct:.1f}% at healthy SINR {kpm.sinr_db:.1f}dB; "
                            f"tuning A3 offset=-1.5dB / TTT=40ms."
                        ),
                    )
                )
        return actions, []
