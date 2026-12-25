from __future__ import annotations

from openran.ntn_xapp import (
    NtnBeamHandoverXApp,
    NtnSatelliteLink,
    compute_doppler_shift_hz,
    compute_propagation_rtt_ms,
    compute_slant_range_km,
    sample_ntn_pass,
)


def test_ntn_physics_slant_range_rtt_and_doppler():
    # Overhead satellite at 550 km -> slant range == 550 km, RTT ~3.67 ms
    assert compute_slant_range_km(550.0, 90.0) == 550.0
    rtt = compute_propagation_rtt_ms(550.0)
    assert 3.5 <= rtt <= 3.9

    # Low elevation increases slant range significantly
    low_slant = compute_slant_range_km(550.0, 15.0)
    assert low_slant > 1400.0

    # Ka-band (20 GHz) at 5400 m/s -> ~360 kHz Doppler shift
    doppler = compute_doppler_shift_hz(20.0, 5400.0)
    assert 350_000.0 < doppler < 370_000.0


def test_ntn_xapp_handover_doppler_comp_and_blackout_alarm():
    xapp = NtnBeamHandoverXApp()
    actions, alarms, telemetry = xapp.evaluate_ntn_links(sample_ntn_pass())

    action_types = {a.action_type for a in actions}
    assert "CONTROL_NTN_BEAM_HANDOVER" in action_types
    assert "CONTROL_NTN_DOPPLER_COMP" in action_types
    assert alarms == []
    assert telemetry[0]["handover_triggered"] is True
    assert telemetry[0]["doppler_comp_triggered"] is True
    assert telemetry[1]["handover_triggered"] is False

    # Descending satellite with no backup raises CRITICAL blackout alarm
    orphan = [
        NtnSatelliteLink(
            sat_id="LEO-ORPHAN",
            node_id="E2-NTN-SAT-99",
            cell_id="CELL-NTN-99",
            altitude_km=550.0,
            elevation_deg=11.0,
            radial_velocity_mps=500.0,
            carrier_freq_ghz=2.0,
        )
    ]
    a2, alarms2, _ = xapp.evaluate_ntn_links(orphan)
    assert a2 == []
    assert len(alarms2) == 1
    assert alarms2[0].alarm_type == "NTN_LINK_BLACKOUT_RISK"
    assert alarms2[0].severity == "CRITICAL"
