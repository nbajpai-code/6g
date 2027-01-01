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

from openran.cell_free_mimo import evaluate_cell_free_mimo
from openran.e2 import E2NodeSimulator
from openran.e2ap_codec import build_e2_setup_pdu, decode_e2ap_pdu, encode_e2ap_pdu
from openran.near_rt_ric import NearRtRic
from openran.ntn_xapp import NtnBeamHandoverXApp, sample_ntn_pass
from openran.pqc_wg11 import assess_pqc_wg11
from openran.sdl import SharedDataLayer
from openran.smo import SmoNonRtRic
from openran.wg11_audit import generate_wg11_compliance_report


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

        # Wake FR3 & SubTHz before active RF/ISAC/Mobility scenarios
        for nid in ("E2-GNB-FR3-02", "E2-GNB-THZ-03"):
            node = sdl.get_node(nid)
            if node:
                node.state = "active"
                sdl.upsert_node(node)

        # 4. 3GPP Rel-20 ISAC sensing obstruction recovery
        sim.set_scenario("isac_obstruction")
        pre_isac_cm = [k for k in sim.emit_kpm_indications() if k.band == "SubTHz"][0].isac_sensing_accuracy_cm
        ric.run_control_tick()
        post_isac_cm = [k for k in sim.emit_kpm_indications() if k.band == "SubTHz"][0].isac_sensing_accuracy_cm

        # 5. High-velocity Mobility handover stabilization
        sim.set_scenario("mobility_wave")
        pre_ho_fail = [k for k in sim.emit_kpm_indications() if k.band == "FR3"][0].handover_failure_rate_pct
        ric.run_control_tick()
        post_ho_fail = [k for k in sim.emit_kpm_indications() if k.band == "FR3"][0].handover_failure_rate_pct

        # 6. WG11 RF Jamming detection & quarantine
        sim.set_scenario("rf_jamming")
        jam_tick = ric.run_control_tick()
        jamming_quarantined = any(
            c["action_type"] == "CONTROL_QUARANTINE_NODE" for c in jam_tick["applied_controls"]
        )

        # 7. E2AP v3.0 wire framing + WG11 HMAC attestation round-trip
        thz_node = sdl.get_node("E2-GNB-THZ-03")
        assert thz_node is not None
        wire = encode_e2ap_pdu(build_e2_setup_pdu(thz_node), shared_secret="benchmark-wg11-key")
        decoded = decode_e2ap_pdu(wire, shared_secret="benchmark-wg11-key")
        e2ap_wire_verified = decoded["message_type"] == "E2SetupRequest" and decoded["e2ap_version"] == "3.0"

        # 8. 3GPP Rel-20 NTN LEO satellite beam handover & Doppler compensation
        ntn_actions, _, _ = NtnBeamHandoverXApp().evaluate_ntn_links(sample_ntn_pass())
        ntn_types = {a.action_type for a in ntn_actions}
        ntn_handover_verified = (
            "CONTROL_NTN_BEAM_HANDOVER" in ntn_types and "CONTROL_NTN_DOPPLER_COMP" in ntn_types
        )

        # 9. WG11 signed compliance attestation
        wg11_report = generate_wg11_compliance_report(sdl, smo)
        wg11_compliant = bool(wg11_report["overall_compliant"]) and len(wg11_report["attestation_sha256"]) == 64

        # 10. 6G Cell-Free Massive MIMO cell-edge gain & Option 7.2x fronthaul gate
        cf_report = evaluate_cell_free_mimo(
            carrier_ghz=12.0,
            bandwidth_mhz=200.0,
            num_aps=16,
            antennas_per_ap=4,
            num_ues=12,
            cluster_size_k=4,
            combining_scheme="L_MMSE",
        )
        cf_mimo_verified = cf_report.cell_edge_gain_x > 1.0 and cf_report.meets_fronthaul_sla

        # 11. 6G Post-Quantum Cryptography (NIST ML-KEM/ML-DSA) WG11 E2 SLA gate
        pqc_report = assess_pqc_wg11(
            interface="E2",
            kem_algorithm="X25519+ML-KEM-768",
            sig_algorithm="ML-DSA-65",
        )
        pqc_wg11_verified = pqc_report.quantum_safe and pqc_report.meets_latency_sla

        audit = sdl.verify_control_audit_integrity()
        return {
            "congestion_relief_prb_pct": congestion_relief_pct,
            "hrllc_latency_before_ms": pre_lat,
            "hrllc_latency_after_ms": post_lat,
            "energy_savings_pct": energy_savings_pct,
            "ai_ran_inference_gpu_units": ai_gpu_units,
            "isac_accuracy_before_cm": pre_isac_cm,
            "isac_accuracy_after_cm": post_isac_cm,
            "mobility_ho_fail_before_pct": pre_ho_fail,
            "mobility_ho_fail_after_pct": post_ho_fail,
            "wg11_jamming_quarantined": jamming_quarantined,
            "e2ap_wire_verified": e2ap_wire_verified,
            "ntn_handover_verified": ntn_handover_verified,
            "wg11_compliance_verified": wg11_compliant,
            "cf_mimo_cell_edge_gain_x": cf_report.cell_edge_gain_x,
            "cf_mimo_verified": cf_mimo_verified,
            "pqc_e2_handshake_ms": pqc_report.total_handshake_ms,
            "pqc_wg11_verified": pqc_wg11_verified,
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
    assert res["isac_accuracy_after_cm"] < 5.0 < res["isac_accuracy_before_cm"], "ISAC beam recovery failed"
    assert res["mobility_ho_fail_after_pct"] < 2.0 < res["mobility_ho_fail_before_pct"], "Mobility HO tuning failed"
    assert res["wg11_jamming_quarantined"] is True, "WG11 failed to quarantine jammed node"
    assert res["e2ap_wire_verified"] is True, "E2AP wire framing round-trip failed"
    assert res["ntn_handover_verified"] is True, "NTN LEO beam handover/Doppler check failed"
    assert res["wg11_compliance_verified"] is True, "WG11 compliance attestation failed"
    assert res["cf_mimo_verified"] is True, "6G CF-mMIMO cell-edge/fronthaul gate failed"
    assert res["pqc_wg11_verified"] is True, "6G PQC WG11 E2 handshake gate failed"
    assert res["audit_integrity_verified"] is True, "Control audit hash integrity failed"


if __name__ == "__main__":
    main()
