"""
Disaggregated 6G E2 Node Simulator (O-CU / O-DU / O-RU · Option 7.2x Split).

Simulates multi-band 6G cells (FR1 3.5 GHz macro coverage, FR3 12 GHz upper
mid-band capacity, Sub-THz 140 GHz ISAC/HRLLC micro-cell) emitting O-RAN
E2SM-KPM v3.0 indications and executing E2SM-RC control actions.
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional
import uuid

from openran.models import CellMetricsKPM, E2ControlAction, E2Node, utc_now_iso
from openran.sdl import SharedDataLayer


def default_6g_topology() -> List[E2Node]:
    return [
        E2Node(
            node_id="E2-GNB-FR1-01",
            ran_function="O-DU",
            cell_id="CELL-SEC1-FR1",
            sector_id="SECTOR-1",
            band="FR1",
            freq_ghz=3.5,
            bandwidth_mhz=100,
            max_tx_power_w=40.0,
        ),
        E2Node(
            node_id="E2-GNB-FR3-02",
            ran_function="O-DU",
            cell_id="CELL-SEC1-FR3",
            sector_id="SECTOR-1",
            band="FR3",
            freq_ghz=12.5,
            bandwidth_mhz=400,
            max_tx_power_w=60.0,
        ),
        E2Node(
            node_id="E2-GNB-THZ-03",
            ran_function="O-RU",
            cell_id="CELL-SEC1-THZ",
            sector_id="SECTOR-1",
            band="SubTHz",
            freq_ghz=140.0,
            bandwidth_mhz=2000,
            max_tx_power_w=25.0,
            slice_quotas={"eMBB": 40.0, "HRLLC": 35.0, "ISAC": 25.0},
        ),
    ]


class E2NodeSimulator:
    """Simulates E2AP telemetry streams and applies E2SM-RC control messages."""

    def __init__(self, sdl: SharedDataLayer, *, seed: int = 2030) -> None:
        self.sdl = sdl
        self._rng = random.Random(seed)
        self._scenario: str = "normal"
        self._prb_offsets: Dict[str, float] = {}
        self._beam_steered_nodes: set[str] = set()
        self._ho_tuned_nodes: set[str] = set()
        for node in default_6g_topology():
            self.sdl.upsert_node(node)

    def set_scenario(self, scenario: str) -> str:
        valid = {
            "normal",
            "traffic_surge",
            "energy_valley",
            "rf_jamming",
            "hrllc_burst",
            "isac_obstruction",
            "mobility_wave",
        }
        clean = scenario.strip().lower()
        if clean not in valid:
            raise ValueError(f"Unknown scenario '{scenario}'. Valid: {sorted(valid)}")
        self._scenario = clean
        self._prb_offsets.clear()
        self._beam_steered_nodes.clear()
        self._ho_tuned_nodes.clear()
        return self._scenario

    @property
    def active_scenario(self) -> str:
        return self._scenario

    def emit_kpm_indications(self) -> List[CellMetricsKPM]:
        """Generate one E2SM-KPM telemetry tick across all registered E2 nodes."""
        indications: List[CellMetricsKPM] = []
        for node in self.sdl.list_nodes():
            jitter = self._rng.uniform(-2.5, 2.5)
            offset = self._prb_offsets.get(node.node_id, 0.0)

            if node.state == "sleep":
                prb = 0.0
                thp = 0.0
                ues = 0
                watts = round(node.max_tx_power_w * 0.12, 2)  # Deep sleep standby
                latency = 0.5
                isac_cm = 50.0
                sinr = 20.0
                ho_fail = 0.0
                rcs_dbm2 = -25.0
                vel_mps = 0.0
            elif node.state == "quarantined":
                prb = 5.0
                thp = 10.0
                ues = 1
                watts = round(node.max_tx_power_w * 0.3, 2)
                latency = 5.0
                isac_cm = 100.0
                sinr = 5.0
                ho_fail = 0.0
                rcs_dbm2 = -20.0
                vel_mps = 0.0
            else:
                base_prb = {"FR1": 52.0, "FR3": 44.0, "SubTHz": 38.0}.get(node.band, 45.0)
                base_lat = {"FR1": 2.2, "FR3": 0.9, "SubTHz": 0.35}.get(node.band, 1.0)
                base_sinr = {"FR1": 18.0, "FR3": 21.0, "SubTHz": 24.0}.get(node.band, 19.0)
                ho_fail = 0.6
                isac_base = 2.5 if node.band == "SubTHz" else (12.0 if node.band == "FR3" else 35.0)
                rcs_dbm2 = -10.0 if node.band == "SubTHz" else -15.0
                vel_mps = 1.2

                if self._scenario == "traffic_surge" and node.band == "FR1":
                    base_prb = 91.0
                    base_lat = 4.8
                elif self._scenario == "energy_valley":
                    base_prb = 9.0 if node.band != "FR1" else 14.0
                elif self._scenario == "rf_jamming" and node.band == "FR3":
                    base_sinr = -4.5
                    ho_fail = 28.0
                    base_lat = 9.5
                elif self._scenario == "hrllc_burst" and node.band == "SubTHz":
                    base_prb = 76.0
                    base_lat = 1.85  # Violates 1.0ms 6G HRLLC SLA unless PRB quota adjusted!
                elif self._scenario == "isac_obstruction" and node.band == "SubTHz":
                    isac_base = 2.8 if node.node_id in self._beam_steered_nodes else 18.5
                    base_sinr = 22.5 if node.node_id in self._beam_steered_nodes else 10.5
                    rcs_dbm2 = 8.5
                    vel_mps = 14.2
                elif self._scenario == "mobility_wave" and node.band == "FR3":
                    ho_fail = 1.4 if node.node_id in self._ho_tuned_nodes else 9.5
                    base_sinr = 15.5
                    vel_mps = 28.0

                prb = max(1.0, min(99.0, round(base_prb + offset + jitter, 2)))
                bw_factor = node.bandwidth_mhz / 100.0
                thp = round(bw_factor * (100.0 - 0.35 * prb) * max(0.2, (base_sinr + 10.0) / 25.0) * 18.0, 2)
                ues = max(1, int(prb * (2.5 if node.band == "FR1" else 1.4)))
                watts = round(node.max_tx_power_w * (0.35 + 0.65 * (prb / 100.0)), 2)
                hrllc_quota = float(node.slice_quotas.get("HRLLC", 30.0))
                lat_relief = max(0.4, 1.0 - max(0.0, (hrllc_quota - 35.0) / 100.0))
                latency = round(max(0.15, base_lat * lat_relief), 3)
                isac_cm = round(isac_base, 2)
                sinr = round(base_sinr + self._rng.uniform(-1.0, 1.0), 2)

            kpm = CellMetricsKPM(
                indication_id=f"KPM-{uuid.uuid4().hex[:8].upper()}",
                node_id=node.node_id,
                cell_id=node.cell_id,
                sector_id=node.sector_id,
                band=node.band,
                timestamp=utc_now_iso(),
                rru_prb_tot_dl_pct=prb,
                drb_ue_thp_dl_mbps=thp,
                rrc_conn_mean=ues,
                pee_energy_watts=watts,
                hrllc_latency_ms=latency,
                isac_sensing_accuracy_cm=isac_cm,
                sinr_db=sinr,
                handover_failure_rate_pct=ho_fail,
                isac_rcs_dbm2=rcs_dbm2,
                isac_target_velocity_mps=vel_mps,
                slice_prb_usage={
                    k: round(prb * (v / 100.0), 2) for k, v in node.slice_quotas.items()
                },
            )
            self.sdl.record_kpm(kpm)
            indications.append(kpm)
        return indications

    def apply_control(self, action: E2ControlAction) -> Optional[E2Node]:
        """Execute an approved E2SM-RC control action against the target E2 node."""
        node = self.sdl.get_node(action.node_id)
        if node is None:
            return None

        if action.action_type == "CONTROL_CELL_SLEEP":
            node.state = "sleep"
        elif action.action_type == "CONTROL_CELL_WAKE":
            node.state = "active"
        elif action.action_type == "CONTROL_QUARANTINE_NODE":
            node.state = "quarantined"
        elif action.action_type == "CONTROL_HANDOVER":
            offload = float(action.parameters.get("offload_prb_pct", 18.0))
            if offload > 0.0:
                self._prb_offsets[node.node_id] = self._prb_offsets.get(node.node_id, 0.0) - offload
                target_id = action.parameters.get("target_node_id")
                if target_id:
                    self._prb_offsets[str(target_id)] = self._prb_offsets.get(str(target_id), 0.0) + offload * 0.6
            if action.parameters.get("a3_offset_db") is not None:
                self._ho_tuned_nodes.add(node.node_id)
        elif action.action_type == "CONTROL_PRB_QUOTA":
            quotas = action.parameters.get("slice_quotas")
            if isinstance(quotas, dict) and abs(sum(float(v) for v in quotas.values()) - 100.0) <= 1.0:
                node.slice_quotas = {str(k): float(v) for k, v in quotas.items()}
        elif action.action_type == "CONTROL_BEAM_STEER":
            self._prb_offsets[node.node_id] = self._prb_offsets.get(node.node_id, 0.0) - 5.0
            self._beam_steered_nodes.add(node.node_id)

        self.sdl.upsert_node(node)
        return node
