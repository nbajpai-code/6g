"""Tests for 3GPP Rel-20 ISAC Sensing xApp and Mobility Handover xApp."""

from __future__ import annotations

from openran.e2 import E2NodeSimulator
from openran.models import E2ControlAction
from openran.near_rt_ric import NearRtRic
from openran.sdl import SharedDataLayer
from openran.security_wg11 import Wg11SecurityGuard


def test_isac_sensing_xapp_re_steers_obstructed_subthz_beam() -> None:
    sdl = SharedDataLayer(":memory:")
    try:
        sim = E2NodeSimulator(sdl, seed=2030)
        ric = NearRtRic(sdl, sim)

        sim.set_scenario("isac_obstruction")
        pre = [k for k in sim.emit_kpm_indications() if k.band == "SubTHz"][0]
        assert pre.isac_sensing_accuracy_cm > 10.0
        assert pre.isac_rcs_dbm2 > 0.0

        tick = ric.run_control_tick()
        assert any(
            c["xapp_name"] == "IsacSensingXApp" and c["action_type"] == "CONTROL_BEAM_STEER"
            for c in tick["applied_controls"]
        )
        assert any(a["alarm_type"] == "ISAC_BEAM_OBSTRUCTION" for a in tick["alarms_raised"])

        post = [k for k in sim.emit_kpm_indications() if k.band == "SubTHz"][0]
        assert post.isac_sensing_accuracy_cm <= 3.5
        assert post.sinr_db > pre.sinr_db
    finally:
        sdl.close()


def test_mobility_handover_xapp_tunes_ho_without_false_quarantine() -> None:
    sdl = SharedDataLayer(":memory:")
    try:
        sim = E2NodeSimulator(sdl, seed=2030)
        ric = NearRtRic(sdl, sim)

        sim.set_scenario("mobility_wave")
        pre = [k for k in sim.emit_kpm_indications() if k.band == "FR3"][0]
        assert pre.handover_failure_rate_pct >= 5.0

        tick = ric.run_control_tick()
        assert any(
            c["xapp_name"] == "MobilityHandoverXApp" and c["action_type"] == "CONTROL_HANDOVER"
            for c in tick["applied_controls"]
        )
        assert not any(c["action_type"] == "CONTROL_QUARANTINE_NODE" for c in tick["applied_controls"])

        post = [k for k in sim.emit_kpm_indications() if k.band == "FR3"][0]
        assert post.handover_failure_rate_pct < 2.0
    finally:
        sdl.close()


def test_wg11_enforces_isac_xapp_rbac_boundaries() -> None:
    sdl = SharedDataLayer(":memory:")
    try:
        sim = E2NodeSimulator(sdl, seed=2030)
        guard = Wg11SecurityGuard()
        forbidden = E2ControlAction(
            control_id="RC-ISAC-BAD",
            xapp_name="IsacSensingXApp",
            node_id="E2-GNB-THZ-03",
            cell_id="CELL-SEC1-THZ",
            action_type="CONTROL_QUARANTINE_NODE",
            parameters={},
        )
        decision = guard.authorize(forbidden, sdl.list_nodes())
        assert decision.allowed is False
        assert decision.wg11_control == "WG11-XAPP-RBAC"
    finally:
        sdl.close()
