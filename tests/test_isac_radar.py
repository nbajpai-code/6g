"""Unit tests for openran.isac_radar."""

import pytest

from openran.isac_radar import analyze_isac_link


def test_analyze_isac_link_fr3_and_thz() -> None:
    fr3 = analyze_isac_link(carrier_ghz=10.0, bandwidth_mhz=400.0, cpi_ms=10.0, snr_db=15.0, sensing_duty_ratio=0.2)
    thz = analyze_isac_link(carrier_ghz=140.0, bandwidth_mhz=2000.0, cpi_ms=10.0, snr_db=15.0, sensing_duty_ratio=0.2)
    assert abs(fr3.range_resolution_m - 0.3747) < 0.01
    assert thz.range_resolution_m < fr3.range_resolution_m
    assert thz.velocity_resolution_m_s < fr3.velocity_resolution_m_s
    assert thz.comm_capacity_gbps > fr3.comm_capacity_gbps


def test_isac_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        analyze_isac_link(0.0, 100.0)
    with pytest.raises(ValueError):
        analyze_isac_link(10.0, 100.0, sensing_duty_ratio=1.0)
