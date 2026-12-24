from __future__ import annotations

import pytest

from openran.e2 import E2NodeSimulator
from openran.sdl import SharedDataLayer
from openran.smo import SmoNonRtRic


def test_smo_a1_policy_validation_o1_kpm_and_o2_airan_rapps():
    sdl = SharedDataLayer(":memory:")
    try:
        sim = E2NodeSimulator(sdl, seed=11)
        smo = SmoNonRtRic(sdl)

        assert len(smo.list_policy_types()) >= 4
        assert len(smo.list_a1_policies()) >= 4

        # Schema validation rejects missing required fields
        with pytest.raises(ValueError, match="missing required"):
            smo.put_a1_policy("ORAN_TrafficSteering_2.0", {"prb_high_threshold_pct": 75.0})

        # Valid A1 policy update succeeds
        pol = smo.put_a1_policy(
            "ORAN_TrafficSteering_2.0",
            {"prb_high_threshold_pct": 72.0, "target_band_preference": "SubTHz"},
            policy_id="POL-TS-CUSTOM",
        )
        assert pol.policy_id == "POL-TS-CUSTOM"

        # Off-peak valley triggers EnergySavingRApp + shifts spare O-Cloud GPUs to AI inference
        sim.set_scenario("energy_valley")
        sim.emit_kpm_indications()
        rapp_out = smo.run_rapps()
        assert rapp_out["energy_saving_rapp"]["action"] == "pushed_a1_policy"
        ai_out = rapp_out["ai_ran_gpu_scheduler_rapp"]
        assert ai_out["total_ai_inference_gpu_units"] > 8.0
        assert ai_out["est_ai_monetization_usd_per_hr"] > 25.0

        o1 = smo.get_o1_kpm_summary()
        assert o1["samples"] == 3
        o2 = smo.get_o2_ocloud_status()
        assert o2["gpu_utilization_pct"] > 80.0
    finally:
        sdl.close()
