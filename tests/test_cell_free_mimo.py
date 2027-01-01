"""Unit tests for 6G Cell-Free Massive MIMO (CF-mMIMO) optimizer."""

from __future__ import annotations

import pytest

from openran.cell_free_mimo import evaluate_cell_free_mimo


def test_cf_mimo_outperforms_cellular_at_cell_edge() -> None:
    report = evaluate_cell_free_mimo(
        carrier_ghz=12.0,
        bandwidth_mhz=200.0,
        num_aps=16,
        antennas_per_ap=4,
        num_ues=12,
        cluster_size_k=4,
        combining_scheme="L_MMSE",
    )
    assert report.cell_edge_5th_pct_se_bps_hz > report.cellular_baseline_5th_pct_se_bps_hz
    assert report.cell_edge_gain_x > 1.0
    assert report.aggregate_throughput_gbps > 0.0
    assert report.meets_fronthaul_sla is True
    assert report.recommended_action == "DEPLOY_USER_CENTRIC_CF_MMIMO"


def test_l_mmse_beats_mr_combining() -> None:
    l_mmse = evaluate_cell_free_mimo(combining_scheme="L_MMSE")
    mr = evaluate_cell_free_mimo(combining_scheme="MR")
    assert l_mmse.mean_spectral_efficiency_bps_hz > mr.mean_spectral_efficiency_bps_hz


def test_pilot_contamination_and_fronthaul_sla_flags() -> None:
    contam = evaluate_cell_free_mimo(num_ues=24, pilot_length=8)
    assert contam.pilot_contamination_penalty_db >= 2.0
    assert contam.recommended_action == "INCREASE_PILOT_LENGTH_TO_REDUCE_CONTAMINATION"

    fh_over = evaluate_cell_free_mimo(bandwidth_mhz=400.0, antennas_per_ap=8, fronthaul_cap_gbps_per_ap=10.0)
    assert fh_over.meets_fronthaul_sla is False
    assert fh_over.recommended_action == "UPGRADE_FRONTHAUL_OR_PRUNE_CLUSTER"


def test_cf_mimo_validation_errors() -> None:
    with pytest.raises(ValueError):
        evaluate_cell_free_mimo(num_aps=4, cluster_size_k=8)
    with pytest.raises(ValueError):
        evaluate_cell_free_mimo(combining_scheme="ZERO_FORCING")
    with pytest.raises(ValueError):
        evaluate_cell_free_mimo(iq_bitwidth=4)
