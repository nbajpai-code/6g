"""6G Sub-THz (100-300 GHz) Propagation & Molecular Absorption Link Budget Engine (v1.3).

Zero-dependency (Python 3.9+ stdlib):
- Computes Free-Space Path Loss (FSPL) at sub-THz carrier frequencies
- Approximates atmospheric molecular absorption attenuation (dB/km) across
  water-vapor resonance windows (140 GHz, 183 GHz peak, 220 GHz, 300 GHz)
- Models ultra-massive MIMO TX/RX array gain, received SNR, and Shannon throughput (Gbps)
"""

from __future__ import annotations

import math
from typing import Any, Dict

SPEED_OF_LIGHT = 299_792_458.0
THERMAL_NOISE_DBM_PER_HZ = -174.0


def molecular_absorption_db_per_km(freq_ghz: float, humidity_pct: float = 50.0) -> float:
    """Estimate atmospheric molecular absorption loss (dB/km) in 100-300 GHz."""
    if not (100.0 <= freq_ghz <= 300.0):
        raise ValueError("freq_ghz must be in [100.0, 300.0] for sub-THz band modeling")
    if not (0.0 <= humidity_pct <= 100.0):
        raise ValueError("humidity_pct must be in [0.0, 100.0]")

    h_scale = 0.4 + 0.012 * humidity_pct
    # Baseline dry-air + water-vapor continuum + 183 GHz H2O absorption peak
    continuum = 0.8 + 0.02 * (freq_ghz - 100.0)
    peak_183 = 26.0 * math.exp(-(((freq_ghz - 183.3) / 9.5) ** 2))
    return round((continuum + peak_183) * h_scale, 3)


def evaluate_thz_link_budget(
    freq_ghz: float = 140.0,
    distance_m: float = 120.0,
    bandwidth_ghz: float = 4.0,
    tx_power_dbm: float = 20.0,
    tx_antenna_elements: int = 256,
    rx_antenna_elements: int = 64,
    noise_figure_db: float = 7.0,
    humidity_pct: float = 50.0,
) -> Dict[str, Any]:
    """Compute full 6G sub-THz wireless link budget and Shannon capacity in Gbps."""
    if distance_m <= 0 or bandwidth_ghz <= 0:
        raise ValueError("distance_m and bandwidth_ghz must be positive")
    if tx_antenna_elements < 1 or rx_antenna_elements < 1:
        raise ValueError("Antenna element counts must be >= 1")

    freq_hz = freq_ghz * 1e9
    fspl_db = 20.0 * math.log10((4.0 * math.pi * distance_m * freq_hz) / SPEED_OF_LIGHT)
    abs_db_km = molecular_absorption_db_per_km(freq_ghz, humidity_pct)
    abs_loss_db = abs_db_km * (distance_m / 1000.0)

    tx_gain_dbi = 10.0 * math.log10(tx_antenna_elements) + 3.0
    rx_gain_dbi = 10.0 * math.log10(rx_antenna_elements) + 3.0
    rx_power_dbm = tx_power_dbm + tx_gain_dbi + rx_gain_dbi - fspl_db - abs_loss_db

    bw_hz = bandwidth_ghz * 1e9
    noise_floor_dbm = THERMAL_NOISE_DBM_PER_HZ + 10.0 * math.log10(bw_hz) + noise_figure_db
    snr_db = rx_power_dbm - noise_floor_dbm
    snr_linear = 10.0 ** (snr_db / 10.0)
    spectral_eff = math.log2(1.0 + max(snr_linear, 0.0))
    capacity_gbps = (bw_hz * spectral_eff) / 1e9

    return {
        "freq_ghz": freq_ghz,
        "distance_m": distance_m,
        "bandwidth_ghz": bandwidth_ghz,
        "fspl_db": round(fspl_db, 2),
        "molecular_absorption_db_per_km": abs_db_km,
        "molecular_absorption_loss_db": round(abs_loss_db, 3),
        "tx_array_gain_dbi": round(tx_gain_dbi, 2),
        "rx_array_gain_dbi": round(rx_gain_dbi, 2),
        "rx_power_dbm": round(rx_power_dbm, 2),
        "snr_db": round(snr_db, 2),
        "spectral_efficiency_bps_hz": round(spectral_eff, 3),
        "shannon_capacity_gbps": round(capacity_gbps, 2),
        "link_closed": snr_db >= 0.0,
    }
