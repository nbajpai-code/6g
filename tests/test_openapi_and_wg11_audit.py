from __future__ import annotations

from openran.e2 import E2NodeSimulator
from openran.near_rt_ric import NearRtRic
from openran.openapi import build_oran_openapi_spec
from openran.sdl import SharedDataLayer
from openran.smo import SmoNonRtRic
from openran.wg11_audit import generate_wg11_compliance_report


def test_oran_openapi_3_1_spec_structure():
    spec = build_oran_openapi_spec()
    assert spec["openapi"] == "3.1.0"
    for route in ("/health", "/metrics", "/openapi.json", "/a1-p/policies", "/e2/nodes", "/ntn/evaluate", "/wg11/compliance"):
        assert route in spec["paths"]


def test_wg11_compliance_report_verifies_invariants_and_signs_sha256():
    sdl = SharedDataLayer(":memory:")
    try:
        sim = E2NodeSimulator(sdl, seed=2030)
        ric = NearRtRic(sdl, sim)
        smo = SmoNonRtRic(sdl)
        sim.set_scenario("rf_jamming")
        ric.run_control_tick()

        report = generate_wg11_compliance_report(sdl, smo)
        assert report["overall_compliant"] is True
        assert report["controls"]["WG11-AUD-01_control_hash_chain"]["status"] == "PASS"
        assert report["controls"]["WG11-SAF-02_zero_blackout_coverage"]["status"] == "PASS"
        assert report["summary"]["quarantined_nodes"] >= 1
        assert len(report["attestation_sha256"]) == 64
    finally:
        sdl.close()
