from __future__ import annotations

from openran.e2 import E2NodeSimulator
from openran.models import E2ControlAction
from openran.near_rt_ric import NearRtRic
from openran.sdl import SharedDataLayer
from openran.security_wg11 import Wg11SecurityGuard, sign_ric_message, verify_ric_message


def test_wg11_blocks_unauthorized_xapp_and_prevents_sector_blackout():
    sdl = SharedDataLayer(":memory:")
    try:
        E2NodeSimulator(sdl, seed=1)
        guard = Wg11SecurityGuard(min_active_cells_per_sector=1)
        nodes = sdl.list_nodes()

        # Unknown xApp denied fail-closed
        rogue = E2ControlAction(
            control_id="RC-ROGUE",
            xapp_name="RogueXApp",
            node_id="E2-GNB-FR1-01",
            cell_id="CELL-SEC1-FR1",
            action_type="CONTROL_CELL_SLEEP",
            parameters={},
        )
        assert guard.authorize(rogue, nodes).allowed is False

        # Put FR3 and SubTHz to sleep; attempting to sleep last active FR1 cell is blocked
        for n in nodes:
            if n.band != "FR1":
                n.state = "sleep"
                sdl.upsert_node(n)
        sleep_last = E2ControlAction(
            control_id="RC-LAST",
            xapp_name="EnergySleepXApp",
            node_id="E2-GNB-FR1-01",
            cell_id="CELL-SEC1-FR1",
            action_type="CONTROL_CELL_SLEEP",
            parameters={},
        )
        dec = guard.authorize(sleep_last, sdl.list_nodes())
        assert dec.allowed is False
        assert "blackout" in dec.reason.lower()

        sig = sign_ric_message(b'{"policy":"test"}', "wg11-secret")
        assert verify_ric_message(b'{"policy":"test"}', sig, "wg11-secret") is True
        assert verify_ric_message(b'{"policy":"tampered"}', sig, "wg11-secret") is False
    finally:
        sdl.close()


def test_near_rt_ric_handles_traffic_surge_hrllc_burst_energy_and_jamming():
    sdl = SharedDataLayer(":memory:")
    try:
        sim = E2NodeSimulator(sdl, seed=7)
        ric = NearRtRic(sdl, sim)

        # 1. Traffic surge triggers TrafficSteeringXApp handover
        sim.set_scenario("traffic_surge")
        tick1 = ric.run_control_tick()
        assert any(c["action_type"] == "CONTROL_HANDOVER" for c in tick1["applied_controls"])

        # 2. HRLLC burst triggers SliceSlaXApp PRB quota boost
        sim.set_scenario("hrllc_burst")
        tick2 = ric.run_control_tick()
        assert any(c["action_type"] == "CONTROL_PRB_QUOTA" for c in tick2["applied_controls"])

        # 3. RF jamming triggers AnomalySecurityXApp quarantine & O1 CRITICAL alarm
        sim.set_scenario("rf_jamming")
        tick3 = ric.run_control_tick()
        assert any(c["action_type"] == "CONTROL_QUARANTINE_NODE" for c in tick3["applied_controls"])
        assert any(a["severity"] == "CRITICAL" for a in tick3["alarms_raised"])

        # 4. Energy valley puts capacity layer to sleep while keeping FR1 anchor active
        sim.set_scenario("energy_valley")
        tick4 = ric.run_control_tick()
        assert any(c["action_type"] == "CONTROL_CELL_SLEEP" for c in tick4["applied_controls"])
        assert sdl.get_node("E2-GNB-FR1-01").state == "active"

        assert sdl.verify_control_audit_integrity()["integrity_verified"] is True
    finally:
        sdl.close()
