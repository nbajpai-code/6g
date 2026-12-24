from __future__ import annotations

from openran.e2 import E2NodeSimulator
from openran.models import E2ControlAction
from openran.sdl import SharedDataLayer


def test_e2_simulator_emits_multiband_kpm_and_applies_rc_controls():
    sdl = SharedDataLayer(":memory:")
    try:
        sim = E2NodeSimulator(sdl, seed=42)
        nodes = sdl.list_nodes()
        assert len(nodes) == 3
        assert {n.band for n in nodes} == {"FR1", "FR3", "SubTHz"}

        kpms = sim.emit_kpm_indications()
        assert len(kpms) == 3
        assert len(sdl.list_kpm()) == 3

        # Traffic surge raises FR1 PRB > 80%; handover control relieves congestion
        sim.set_scenario("traffic_surge")
        surge_fr1 = [k for k in sim.emit_kpm_indications() if k.band == "FR1"][0]
        assert surge_fr1.rru_prb_tot_dl_pct > 85.0

        action = E2ControlAction(
            control_id="RC-001",
            xapp_name="TrafficSteeringXApp",
            node_id="E2-GNB-FR1-01",
            cell_id="CELL-SEC1-FR1",
            action_type="CONTROL_HANDOVER",
            parameters={"offload_prb_pct": 25.0, "target_node_id": "E2-GNB-FR3-02"},
        )
        sim.apply_control(action)
        sdl.record_control(action, status="applied")

        after_fr1 = [k for k in sim.emit_kpm_indications() if k.band == "FR1"][0]
        assert after_fr1.rru_prb_tot_dl_pct < surge_fr1.rru_prb_tot_dl_pct

        audit = sdl.verify_control_audit_integrity()
        assert audit["total_controls"] == 1
        assert audit["integrity_verified"] is True
    finally:
        sdl.close()
