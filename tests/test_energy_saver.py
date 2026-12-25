"""Unit tests for openran.energy_saver."""

import pytest

from openran.energy_saver import optimize_cell_energy, select_sleep_mode


def test_select_sleep_mode_respects_wakeup_sla() -> None:
    assert select_sleep_mode(0.02, max_wakeup_ms=100.0) == "SM4"
    assert select_sleep_mode(0.02, max_wakeup_ms=10.0) == "SM3"
    assert select_sleep_mode(0.02, max_wakeup_ms=0.5) == "SM1"
    assert select_sleep_mode(0.75, max_wakeup_ms=100.0) == "ACTIVE"


def test_optimize_cell_energy_reduces_kwh_and_co2() -> None:
    loads = [0.02, 0.05, 0.08, 0.15, 0.45, 0.80, 0.65, 0.12]
    plan = optimize_cell_energy("gNB-001", loads, peak_power_kw=2.0, max_wakeup_ms=10.0)
    assert plan.saved_kwh > 0
    assert plan.savings_percent > 15.0
    assert plan.co2_saved_kg > 0
    assert plan.hourly_modes[0] == "SM3"
    assert plan.hourly_modes[5] == "ACTIVE"


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError):
        select_sleep_mode(1.5)
    with pytest.raises(ValueError):
        optimize_cell_energy("gNB", [])
