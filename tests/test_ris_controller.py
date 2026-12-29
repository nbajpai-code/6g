"""Unit tests for 6G Reconfigurable Intelligent Surface (RIS) optimizer."""

from __future__ import annotations

import pytest

from openran.ris_controller import (
    evaluate_ris_link,
    phase_quantization_loss_db,
    synthesize_phase_profile,
)


def test_phase_quantization_loss_decreases_with_more_bits() -> None:
    loss_1 = phase_quantization_loss_db(1)
    loss_2 = phase_quantization_loss_db(2)
    loss_3 = phase_quantization_loss_db(3)
    loss_ideal = phase_quantization_loss_db(0)

    assert loss_ideal == 0.0
    assert 3.8 < loss_1 < 4.1  # ~3.92 dB for 1-bit RIS
    assert 0.8 < loss_2 < 1.0  # ~0.91 dB for 2-bit RIS
    assert 0.15 < loss_3 < 0.30  # ~0.22 dB for 3-bit RIS
    assert loss_1 > loss_2 > loss_3 > loss_ideal


def test_synthesize_phase_profile_quantizes_to_discrete_grid() -> None:
    prof = synthesize_phase_profile(
        num_elements=128,
        incident_angle_deg=-15.0,
        target_angle_deg=30.0,
        phase_bits=2,
        sample_limit=6,
    )
    assert prof.num_states == 4
    assert len(prof.sample_element_phases_deg) == 6
    assert all(p in {0.0, 90.0, 180.0, 270.0} for p in prof.sample_element_phases_deg)
    assert prof.to_dict()["num_elements"] == 128


def test_ris_n2_array_scaling_and_active_ris_recovery() -> None:
    small = evaluate_ris_link(carrier_ghz=28.0, num_elements=128, tx_ris_dist_m=30.0, ris_rx_dist_m=20.0)
    large = evaluate_ris_link(carrier_ghz=28.0, num_elements=256, tx_ris_dist_m=30.0, ris_rx_dist_m=20.0)
    active = evaluate_ris_link(
        carrier_ghz=28.0,
        num_elements=256,
        tx_ris_dist_m=30.0,
        ris_rx_dist_m=20.0,
        active_gain_db=15.0,
    )

    # Doubling N increases coherent beamforming gain by 20*log10(2) ~= 6.02 dB
    assert pytest.approx(large.ris_beamforming_gain_db - small.ris_beamforming_gain_db, abs=0.05) == 6.02
    assert active.active_ris is True
    assert active.snr_db > large.snr_db
    assert active.panel_power_mw > large.panel_power_mw
    assert active.nlos_recovery_gain_db > 3.0
    assert active.recommended_action == "ACTIVATE_RIS_REFLECTION"


def test_ris_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError):
        phase_quantization_loss_db(-1)
    with pytest.raises(ValueError):
        phase_quantization_loss_db(9)
    with pytest.raises(ValueError):
        synthesize_phase_profile(num_elements=64, incident_angle_deg=95.0, target_angle_deg=10.0)
    with pytest.raises(ValueError):
        evaluate_ris_link(carrier_ghz=0.0)
    with pytest.raises(ValueError):
        evaluate_ris_link(carrier_ghz=28.0, active_gain_db=30.0)
