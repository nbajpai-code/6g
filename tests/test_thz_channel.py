"""Tests for 6G sub-THz channel propagation and link budget engine."""

from __future__ import annotations

import pytest

from openran.thz_channel import evaluate_thz_link_budget, molecular_absorption_db_per_km


def test_140ghz_window_beats_183ghz_water_vapor_peak() -> None:
    loss_140 = molecular_absorption_db_per_km(140.0, humidity_pct=60.0)
    loss_183 = molecular_absorption_db_per_km(183.3, humidity_pct=60.0)
    assert loss_183 > loss_140 * 5.0

    link = evaluate_thz_link_budget(freq_ghz=140.0, distance_m=100.0, bandwidth_ghz=4.0)
    assert link["link_closed"] is True
    assert link["shannon_capacity_gbps"] > 5.0


def test_invalid_thz_frequency_rejected() -> None:
    with pytest.raises(ValueError):
        molecular_absorption_db_per_km(28.0)
