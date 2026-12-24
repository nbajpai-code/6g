"""
Standards-aligned O-RAN Alliance & 3GPP Rel-19/20 (6G) Data Models.

Covers:
- O-RAN WG3 E2AP / E2SM-KPM v3.0 KPIs + 6G ISAC & HRLLC extensions
- O-RAN WG3 E2SM-RC RAN Control Actions
- O-RAN WG2 A1 Policy Objects
- O-RAN WG10 O1 FCAPS Alarms
- O-RAN WG6 O2 O-Cloud Infrastructure & AI-RAN GPU Pools
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# Standard O-RAN A1 Policy Types
A1_POLICY_TYPES: Dict[str, Dict[str, Any]] = {
    "ORAN_TrafficSteering_2.0": {
        "policy_type_id": "ORAN_TrafficSteering_2.0",
        "title": "O-RAN WG2 Traffic Steering Policy",
        "required_fields": ["prb_high_threshold_pct", "target_band_preference"],
        "defaults": {"prb_high_threshold_pct": 80.0, "target_band_preference": "FR3"},
    },
    "ORAN_EnergySaving_1.0": {
        "policy_type_id": "ORAN_EnergySaving_1.0",
        "title": "O-RAN WG2 Cell Sleep & Energy Saving Policy",
        "required_fields": ["prb_sleep_threshold_pct", "min_active_cells_per_sector"],
        "defaults": {"prb_sleep_threshold_pct": 18.0, "min_active_cells_per_sector": 1},
    },
    "ORAN_SliceSLA_6G_1.0": {
        "policy_type_id": "ORAN_SliceSLA_6G_1.0",
        "title": "6G Multi-Slice SLA Policy (eMBB / HRLLC / ISAC)",
        "required_fields": ["hrllc_max_latency_ms", "hrllc_min_prb_pct", "isac_min_prb_pct"],
        "defaults": {
            "hrllc_max_latency_ms": 1.0,
            "hrllc_min_prb_pct": 30.0,
            "isac_min_prb_pct": 15.0,
        },
    },
    "ORAN_IsacSensing_6G_1.0": {
        "policy_type_id": "ORAN_IsacSensing_6G_1.0",
        "title": "3GPP Rel-20 6G ISAC Sensing & Beam Protection Policy",
        "required_fields": ["max_sensing_error_cm", "beam_resteer_enabled"],
        "defaults": {
            "max_sensing_error_cm": 5.0,
            "beam_resteer_enabled": 1.0,
            "sensing_mode": "monostatic",
        },
    },
}

# Standard O-RAN WG3 E2SM-RC Control Styles
VALID_RC_ACTIONS = frozenset(
    {
        "CONTROL_HANDOVER",
        "CONTROL_PRB_QUOTA",
        "CONTROL_CELL_SLEEP",
        "CONTROL_CELL_WAKE",
        "CONTROL_BEAM_STEER",
        "CONTROL_QUARANTINE_NODE",
    }
)


@dataclass
class E2Node:
    node_id: str
    ran_function: str  # O-CU-CP | O-CU-UP | O-DU | O-RU | gNB-Combined
    cell_id: str
    sector_id: str
    band: str  # FR1 (3.5 GHz) | FR3 (12 GHz) | SubTHz (140 GHz)
    freq_ghz: float
    bandwidth_mhz: int
    split_option: str = "7.2x"
    state: str = "active"  # active | sleep | quarantined
    max_tx_power_w: float = 40.0
    slice_quotas: Dict[str, float] = field(
        default_factory=lambda: {"eMBB": 55.0, "HRLLC": 30.0, "ISAC": 15.0}
    )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CellMetricsKPM:
    """O-RAN E2SM-KPM v3.0 Indication payload with 6G IMT-2030 extensions."""

    indication_id: str
    node_id: str
    cell_id: str
    sector_id: str
    band: str
    timestamp: str
    # Standard 3GPP / E2SM-KPM counters
    rru_prb_tot_dl_pct: float        # RRU.PrbTotDl (%)
    drb_ue_thp_dl_mbps: float        # DRB.UEThpDl (Mbps)
    rrc_conn_mean: int               # RRC.ConnMean (connected UEs)
    pee_energy_watts: float          # PEE.EnergyConsumption (W)
    # 6G IMT-2030 KPIs
    hrllc_latency_ms: float          # Hyper-Reliable Low-Latency Comm (ms)
    isac_sensing_accuracy_cm: float  # Integrated Sensing & Comm accuracy (cm)
    sinr_db: float                   # Signal-to-Interference-plus-Noise Ratio (dB)
    handover_failure_rate_pct: float = 0.5
    isac_rcs_dbm2: float = -12.0     # 3GPP Rel-20 ISAC Radar Cross Section (dBsm)
    isac_target_velocity_mps: float = 0.0  # ISAC Doppler target velocity (m/s)
    slice_prb_usage: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class E2ControlAction:
    """O-RAN E2SM-RC RAN Control Request emitted by an xApp."""

    control_id: str
    xapp_name: str
    node_id: str
    cell_id: str
    action_type: str  # VALID_RC_ACTIONS
    parameters: Dict[str, Any]
    priority: int = 50  # Higher wins during Near-RT RIC conflict mitigation (1-100)
    reason: str = ""
    timestamp: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class A1Policy:
    """O-RAN WG2 A1 Policy Instance pushed from Non-RT RIC to Near-RT RIC."""

    policy_id: str
    policy_type_id: str
    scope: Dict[str, Any]
    statement: Dict[str, Any]
    enforced: bool = True
    created_by: str = "non-rt-ric"
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class O1Alarm:
    """O-RAN WG10 O1 Fault Management (FM) Alarm."""

    alarm_id: str
    source_node_id: str
    severity: str  # CRITICAL | MAJOR | MINOR | WARNING
    alarm_type: str
    description: str
    cleared: bool = False
    raised_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class OCloudNode:
    """O-RAN WG6 O2 O-Cloud compute/GPU pool supporting AI-RAN co-scheduling."""

    ocloud_id: str
    site_name: str
    total_gpu_units: float
    ran_allocated_gpu: float
    ai_workload_gpu: float
    power_budget_watts: float = 600.0
    status: str = "healthy"

    @property
    def idle_gpu_units(self) -> float:
        return max(0.0, round(self.total_gpu_units - self.ran_allocated_gpu - self.ai_workload_gpu, 2))

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["idle_gpu_units"] = self.idle_gpu_units
        return data
