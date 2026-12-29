"""Unit tests for 6G AI-Native Semantic Communications engine."""

from __future__ import annotations

import pytest

from openran.semantic_comm import SEMANTIC_PROFILES, evaluate_semantic_link


def test_semantic_cliff_advantage_at_low_snr() -> None:
    low_snr = evaluate_semantic_link("HOLOGRAPHIC_XR", snr_db=2.0, bandwidth_mhz=400.0)
    assert low_snr.semantic_fidelity > low_snr.bit_level_fidelity
    assert low_snr.cliff_advantage_pct > 50.0
    assert low_snr.bandwidth_savings_pct > 85.0
    assert low_snr.effective_semantic_gbps > low_snr.shannon_bit_capacity_gbps
    assert low_snr.meets_latency_sla is True
    assert low_snr.selected_mode in {"PURE_SEMANTIC", "HYBRID_SEMANTIC"}

    # Tight latency SLA below codec overhead forces fallback at low SNR
    tight_sla = evaluate_semantic_link("HOLOGRAPHIC_XR", snr_db=2.0, bandwidth_mhz=100.0, max_latency_ms=1.0)
    assert tight_sla.meets_latency_sla is False
    assert tight_sla.selected_mode == "DEGRADED_FALLBACK"


def test_high_snr_wideband_selects_bit_level() -> None:
    high_snr = evaluate_semantic_link("VOICE_NEURAL_CODEC", snr_db=20.0, bandwidth_mhz=100.0)
    assert high_snr.bit_level_fidelity > 0.99
    assert high_snr.selected_mode == "BIT_LEVEL"
    assert high_snr.meets_latency_sla is True


def test_all_builtin_profiles_evaluate_cleanly() -> None:
    for task in SEMANTIC_PROFILES:
        rep = evaluate_semantic_link(task, snr_db=1.0, bandwidth_mhz=200.0)
        as_map = rep.to_dict()
        assert as_map["task_type"] == task
        assert 0.0 <= rep.semantic_fidelity <= 1.0
        assert 0.0 <= rep.bit_level_fidelity <= 1.0


def test_semantic_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError):
        evaluate_semantic_link("UNKNOWN_TASK", snr_db=5.0)
    with pytest.raises(ValueError):
        evaluate_semantic_link("AUTONOMOUS_V2X", snr_db=5.0, bandwidth_mhz=0.0)
    with pytest.raises(ValueError):
        evaluate_semantic_link("AUTONOMOUS_V2X", snr_db=5.0, semantic_fidelity_target=1.5)
