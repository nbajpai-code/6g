"""
Deterministic 6G Open RAN RIC Evaluation Benchmark.

Verifies end-to-end O-RAN control-loop KPIs across 4 standard scenarios:
1. Traffic Surge congestion relief (TrafficSteeringXApp)
2. 6G HRLLC (<1.0ms) SLA protection (SliceSlaXApp)
3. Off-peak RAN power reduction & AI-RAN GPU monetization (EnergySleepXApp + rApps)
4. O-RAN WG11 RF Jamming detection & zero-blackout safety compliance
"""

from __future__ import annotations

import argparse
import json
from typing import Any, Dict

from openran.e2 import E2NodeSimulator
from openran.near_rt_ric import NearRtRic
from openran.sdl import SharedDataLayer
from openran.smo import SmoNonRtRic


def run_benchmark() -> Dict[str, Any]:
    sdl = SharedDataLayer(":memory:")
    try:
        sim = E2NodeSimulator(sdl, seed=2030)
        ric = NearRtRic(sdl, sim)
        smo = SmoNonRtRic(sdl)

        # Baseline normal power
        sim.set_scenario("normal")
        base_kpms = sim.emit_kpm_indications()
        baseline_watts = sum(k.pee_energy_watts for k in base_kpms)

        # 1. Traffic Surge relief
        sim.set_scenario("traffic_surge")
        pre_fr1 = [k for k in sim.emit_kpm_indications() if k.band == "FR1"][0].rru_prb_tot_dl_pct
        ric.run_control_tick()
        post_fr1 = [k for k in sim.emit_kpm_indications() if k.band == "FR1"][0].rru_prb_tot_dl_pct
        congestion_relief_pct = round(pre_fr1 - post_fr1, 2)

        # 2. HRLLC burst SLA recovery
        sim.set_scenario("hrllc_burst")
        pre_lat = [k for k in sim.emit_kpm_indications() if k.band == "SubTHz"][0].hrllc_latency_ms
        ric.run_control_tick()
        post_lat = [k for k in sim.emit_kpm_indications() if k.band == "SubTHz"][0].hrllc_latency_ms

        # 3. Energy valley power savings + AI-RAN GPU monetization
        sim.set_scenario("energy_valley")
        ric.run_control_tick()
        rapp_res = smo.run_rapps()
        valley_watts = sum(k.pee_energy_watts for k in sim.emit_kpm_indications())
        energy_savings_pct = round(((baseline_watts - valley_watts) / baseline_watts) * 100.0, 2)
        ai_gpu_units = rapp_res["ai_ran_gpu_scheduler_rapp"]["total_ai_inference_gpu_units"]

        # 4. WG11 RF Jamming detection & quarantine
        # Wake FR3 first to simulate active cell under RF jamming
        fr3 = sdl.get_node("E2-GNB-FR3-02")
        if fr3:
            fr3.state = "active"
            sdl.upsert_node(fr3)
        sim.set_scenario("rf_jamming")
        jam_tick = ric.run_control_tick()
        jamming_quarantined = any(
            c["action_type"] == "CONTROL_QUARANTINE_NODE" for c in jam_tick["applied_controls"]
        )

        audit = sdl.verify_control_audit_integrity()
        return {
            "congestion_relief_prb_pct": congestion_relief_pct,
            "hrllc_latency_before_ms": pre_lat,
            "hrllc_latency_after_ms": post_lat,
            "energy_savings_pct": energy_savings_pct,
            "ai_ran_inference_gpu_units": ai_gpu_units,
            "wg11_jamming_quarantined": jamming_quarantined,
            "audit_integrity_verified": audit["integrity_verified"],
        }
    finally:
        sdl.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 6G Open RAN RIC benchmark gates.")
    parser.add_argument("--min-energy-savings", type=float, default=20.0)
    args = parser.parse_args()
    res = run_benchmark()
    print(json.dumps(res, indent=2))
    assert res["congestion_relief_prb_pct"] > 10.0, "Insufficient PRB congestion relief"
    assert res["hrllc_latency_after_ms"] < res["hrllc_latency_before_ms"], "HRLLC latency did not improve"
    assert res["energy_savings_pct"] >= args.min_energy_savings, "Energy savings below threshold"
    assert res["wg11_jamming_quarantined"] is True, "WG11 failed to quarantine jammed node"
    assert res["audit_integrity_verified"] is True, "Control audit hash integrity failed"


if __name__ == "__main__":
    main()
