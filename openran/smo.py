"""
O-RAN SMO (Service Management & Orchestration) & Non-RT RIC Platform.

Exposes:
- A1 Policy Management Interface (O-RAN.WG2.A1AP) with strict schema validation
- O1 FCAPS Interface (Performance Management KPM summary & Fault Management alarms)
- O2 Cloud Interface (O-Cloud GPU/baseband inventory for AI-RAN co-scheduling)
- Non-RT RIC rApp orchestration loop (>1s control loop)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
import uuid

from openran.models import A1_POLICY_TYPES, A1Policy, OCloudNode
from openran.rapps import AiRanGpuSchedulerRApp, EnergySavingRApp
from openran.sdl import SharedDataLayer


def default_ocloud_inventory() -> List[OCloudNode]:
    return [
        OCloudNode(
            ocloud_id="OCLOUD-EDGE-01",
            site_name="Metro-Edge-Site-A",
            total_gpu_units=8.0,
            ran_allocated_gpu=4.0,
            ai_workload_gpu=2.0,
            power_budget_watts=1200.0,
        ),
        OCloudNode(
            ocloud_id="OCLOUD-EDGE-02",
            site_name="Metro-Edge-Site-B",
            total_gpu_units=8.0,
            ran_allocated_gpu=3.5,
            ai_workload_gpu=2.5,
            power_budget_watts=1200.0,
        ),
    ]


class SmoNonRtRic:
    """SMO + Non-RT RIC implementing O-RAN A1, O1, and O2 interfaces."""

    def __init__(self, sdl: SharedDataLayer) -> None:
        self.sdl = sdl
        self.energy_rapp = EnergySavingRApp()
        self.airan_rapp = AiRanGpuSchedulerRApp()
        for node in default_ocloud_inventory():
            self.sdl.upsert_ocloud(node)
        # Seed default O-RAN A1 policies
        for ptype_id, spec in A1_POLICY_TYPES.items():
            self.sdl.upsert_policy(
                A1Policy(
                    policy_id=f"POL-DEFAULT-{ptype_id.split('_')[1].upper()}",
                    policy_type_id=ptype_id,
                    scope={"sector_id": "SECTOR-1"},
                    statement=dict(spec["defaults"]),
                    created_by="smo-bootstrap",
                )
            )

    # --- A1 Interface ---
    def list_policy_types(self) -> List[Dict[str, Any]]:
        return list(A1_POLICY_TYPES.values())

    def put_a1_policy(
        self,
        policy_type_id: str,
        statement: Dict[str, Any],
        *,
        scope: Optional[Dict[str, Any]] = None,
        policy_id: Optional[str] = None,
        created_by: str = "smo-operator",
    ) -> A1Policy:
        spec = A1_POLICY_TYPES.get(policy_type_id)
        if not spec:
            raise ValueError(
                f"Unknown A1 policy_type_id '{policy_type_id}'. Valid: {sorted(A1_POLICY_TYPES)}"
            )
        missing = [f for f in spec["required_fields"] if f not in statement]
        if missing:
            raise ValueError(
                f"A1 policy '{policy_type_id}' missing required statement fields: {missing}"
            )
        policy = A1Policy(
            policy_id=policy_id or f"POL-{uuid.uuid4().hex[:8].upper()}",
            policy_type_id=policy_type_id,
            scope=scope or {"sector_id": "SECTOR-1"},
            statement=dict(statement),
            created_by=created_by,
        )
        self.sdl.upsert_policy(policy)
        return policy

    def list_a1_policies(self, *, policy_type_id: Optional[str] = None) -> List[Dict[str, Any]]:
        return [p.to_dict() for p in self.sdl.list_policies(policy_type_id=policy_type_id)]

    def get_a1_policy(self, policy_id: str) -> Optional[Dict[str, Any]]:
        pol = self.sdl.get_policy(policy_id)
        return pol.to_dict() if pol is not None else None

    def delete_a1_policy(self, policy_id: str) -> bool:
        return self.sdl.delete_policy(policy_id)

    # --- O1 FCAPS Interface ---
    def get_o1_kpm_summary(self) -> Dict[str, Any]:
        recent = self.sdl.list_kpm(limit=30)
        nodes = self.sdl.list_nodes()
        if not recent:
            return {
                "nodes_total": len(nodes),
                "nodes_active": sum(1 for n in nodes if n.state == "active"),
                "nodes_sleep": sum(1 for n in nodes if n.state == "sleep"),
                "nodes_quarantined": sum(1 for n in nodes if n.state == "quarantined"),
                "samples": 0,
            }
        avg_prb = sum(float(k["rru_prb_tot_dl_pct"]) for k in recent) / len(recent)
        avg_lat = sum(float(k["hrllc_latency_ms"]) for k in recent) / len(recent)
        total_watts = sum(float(k["pee_energy_watts"]) for k in recent[: len(nodes)])
        avg_thp = sum(float(k["drb_ue_thp_dl_mbps"]) for k in recent) / len(recent)
        return {
            "nodes_total": len(nodes),
            "nodes_active": sum(1 for n in nodes if n.state == "active"),
            "nodes_sleep": sum(1 for n in nodes if n.state == "sleep"),
            "nodes_quarantined": sum(1 for n in nodes if n.state == "quarantined"),
            "samples": len(recent),
            "avg_prb_pct": round(avg_prb, 2),
            "avg_hrllc_latency_ms": round(avg_lat, 3),
            "avg_dl_throughput_mbps": round(avg_thp, 2),
            "instant_ran_power_watts": round(total_watts, 2),
        }

    # --- O2 O-Cloud Interface ---
    def get_o2_ocloud_status(self) -> Dict[str, Any]:
        nodes = self.sdl.list_ocloud()
        total_gpu = sum(n.total_gpu_units for n in nodes)
        ran_gpu = sum(n.ran_allocated_gpu for n in nodes)
        ai_gpu = sum(n.ai_workload_gpu for n in nodes)
        return {
            "ocloud_nodes_count": len(nodes),
            "total_gpu_units": round(total_gpu, 2),
            "ran_allocated_gpu": round(ran_gpu, 2),
            "ai_workload_gpu": round(ai_gpu, 2),
            "gpu_utilization_pct": round(((ran_gpu + ai_gpu) / total_gpu) * 100.0, 2) if total_gpu else 0.0,
            "nodes": [n.to_dict() for n in nodes],
        }

    def scale_o2_ocloud(
        self, ocloud_id: str, *, ran_allocated_gpu: float, ai_workload_gpu: float
    ) -> Dict[str, Any]:
        target = next((n for n in self.sdl.list_ocloud() if n.ocloud_id == ocloud_id), None)
        if target is None:
            raise ValueError(f"Unknown O-Cloud node '{ocloud_id}'.")
        if ran_allocated_gpu < 0 or ai_workload_gpu < 0:
            raise ValueError("GPU allocations must be non-negative.")
        if ran_allocated_gpu + ai_workload_gpu > target.total_gpu_units:
            raise ValueError(
                f"Requested GPU units ({ran_allocated_gpu + ai_workload_gpu:.2f}) exceed "
                f"capacity ({target.total_gpu_units:.2f}) on {ocloud_id}."
            )
        target.ran_allocated_gpu = round(float(ran_allocated_gpu), 2)
        target.ai_workload_gpu = round(float(ai_workload_gpu), 2)
        self.sdl.upsert_ocloud(target)
        return target.to_dict()

    # --- Non-RT RIC rApp Loop ---
    def run_rapps(self) -> Dict[str, Any]:
        return {
            "energy_saving_rapp": self.energy_rapp.evaluate(self.sdl),
            "ai_ran_gpu_scheduler_rapp": self.airan_rapp.evaluate(self.sdl),
        }
