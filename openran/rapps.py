"""
O-RAN Non-RT RIC rApps (>1s Control Loop):
- EnergySavingRApp: emits A1 ORAN_EnergySaving_1.0 policies during off-peak valleys
- AiRanGpuSchedulerRApp: implements AI-RAN Alliance (AI-and-RAN) GPU co-scheduling,
  reallocating idle baseband GPU capacity to external AI/LLM inference workloads
  during off-peak radio traffic valleys.
"""

from __future__ import annotations

from typing import Any, Dict, List
import uuid

from openran.models import A1Policy
from openran.sdl import SharedDataLayer


class EnergySavingRApp:
    """Monitors aggregate O1/KPM cell load and updates A1 Energy-Saving policies."""

    name = "EnergySavingRApp"

    def evaluate(self, sdl: SharedDataLayer) -> Dict[str, Any]:
        recent = sdl.list_kpm(limit=12)
        if not recent:
            return {"rapp": self.name, "action": "noop", "reason": "No KPM telemetry available."}

        avg_prb = sum(float(k.get("rru_prb_tot_dl_pct", 0.0)) for k in recent) / len(recent)
        if avg_prb < 25.0:
            policy = A1Policy(
                policy_id="POL-ES-OFFPEAK",
                policy_type_id="ORAN_EnergySaving_1.0",
                scope={"sector_id": "SECTOR-1"},
                statement={"prb_sleep_threshold_pct": 22.0, "min_active_cells_per_sector": 1},
                created_by=self.name,
            )
            sdl.upsert_policy(policy)
            return {
                "rapp": self.name,
                "action": "pushed_a1_policy",
                "avg_prb_pct": round(avg_prb, 2),
                "policy": policy.to_dict(),
            }

        policy = A1Policy(
            policy_id="POL-ES-PEAK",
            policy_type_id="ORAN_EnergySaving_1.0",
            scope={"sector_id": "SECTOR-1"},
            statement={"prb_sleep_threshold_pct": 10.0, "min_active_cells_per_sector": 2},
            created_by=self.name,
        )
        sdl.upsert_policy(policy)
        return {
            "rapp": self.name,
            "action": "tightened_a1_policy",
            "avg_prb_pct": round(avg_prb, 2),
            "policy": policy.to_dict(),
        }


class AiRanGpuSchedulerRApp:
    """
    AI-RAN Alliance (AI-and-RAN) GPU Co-Scheduling rApp.

    Dynamically scales RAN baseband GPU reservations based on live PRB demand
    and allocates spare O-Cloud GPU units to revenue-generating AI inference
    workloads (e.g., edge LLM inference), tracking estimated hourly revenue.
    """

    name = "AiRanGpuSchedulerRApp"
    gpu_hourly_rate_usd: float = 3.20

    def evaluate(self, sdl: SharedDataLayer) -> Dict[str, Any]:
        recent = sdl.list_kpm(limit=6)
        ocloud_nodes = sdl.list_ocloud()
        if not ocloud_nodes:
            return {"rapp": self.name, "action": "noop", "reason": "No O-Cloud nodes registered."}

        avg_prb = (
            sum(float(k.get("rru_prb_tot_dl_pct", 0.0)) for k in recent) / len(recent)
            if recent
            else 40.0
        )

        allocations: List[Dict[str, Any]] = []
        total_ai_gpu = 0.0
        for node in ocloud_nodes:
            # Reserve baseband GPU proportional to RAN PRB load (minimum 25% headroom)
            ran_fraction = max(0.25, min(0.85, (avg_prb / 100.0) * 0.85 + 0.10))
            node.ran_allocated_gpu = round(node.total_gpu_units * ran_fraction, 2)
            # Allocate 90% of remaining idle GPUs to external AI inference workloads
            spare = max(0.0, node.total_gpu_units - node.ran_allocated_gpu)
            node.ai_workload_gpu = round(spare * 0.90, 2)
            sdl.upsert_ocloud(node)
            total_ai_gpu += node.ai_workload_gpu
            allocations.append(node.to_dict())

        return {
            "rapp": self.name,
            "schedule_id": f"AIRAN-{uuid.uuid4().hex[:6].upper()}",
            "avg_ran_prb_pct": round(avg_prb, 2),
            "total_ai_inference_gpu_units": round(total_ai_gpu, 2),
            "est_ai_monetization_usd_per_hr": round(total_ai_gpu * self.gpu_hourly_rate_usd, 2),
            "ocloud_nodes": allocations,
        }
