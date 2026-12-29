"""6G Reconfigurable Intelligent Surface (RIS) Smart Radio Environment Optimizer.

Models passive and active metasurface panels for 6G FR3 (7-24 GHz) and Sub-THz
(100-300 GHz) NLoS blockage recovery:
- Far-field cascaded gNB-RIS-UE path loss with coherent N^2 array gain
- Discrete b-bit PIN/varactor phase-shifter quantization loss (sinc^2 efficiency)
- Progressive ULA phase-shift profile synthesis for arbitrary steering angles
- Active RIS amplification & power-budget accounting vs blocked direct path
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Dict, List

_C_M_S = 299_792_458.0
_THERMAL_NOISE_DBM_HZ = -174.0


@dataclass(frozen=True)
class RisPhaseProfile:
    """Discrete phase-shift profile synthesized across a 1D/ULA RIS panel."""

    num_elements: int
    incident_angle_deg: float
    target_angle_deg: float
    phase_bits: int
    num_states: int
    phase_step_rad: float
    quantization_loss_db: float
    sample_element_phases_deg: List[float]

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class RisLinkReport:
    """6G RIS-assisted cascaded link budget and NLoS outage recovery report."""

    carrier_ghz: float
    num_elements: int
    phase_bits: int
    active_ris: bool
    cascaded_path_loss_db: float
    ris_beamforming_gain_db: float
    quantization_loss_db: float
    rx_power_dbm: float
    snr_db: float
    shannon_throughput_gbps: float
    direct_nlos_snr_db: float
    nlos_recovery_gain_db: float
    panel_power_mw: float
    recommended_action: str

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def phase_quantization_loss_db(phase_bits: int) -> float:
    """Return coherent array gain loss (dB, >= 0) for b-bit uniform phase quantization.

    phase_bits == 0 denotes ideal continuous phase shifters (0.0 dB loss).
    For b >= 1, efficiency is sinc^2(1 / 2^b) = (sin(pi / 2^b) / (pi / 2^b))^2.
    """
    if phase_bits < 0 or phase_bits > 8:
        raise ValueError("phase_bits must be an integer in [0, 8].")
    if phase_bits == 0:
        return 0.0
    delta = math.pi / (2**phase_bits)
    efficiency = (math.sin(delta) / delta) ** 2
    return round(-10.0 * math.log10(efficiency), 4)


def synthesize_phase_profile(
    num_elements: int,
    incident_angle_deg: float,
    target_angle_deg: float,
    element_spacing_lambda: float = 0.5,
    phase_bits: int = 2,
    sample_limit: int = 8,
) -> RisPhaseProfile:
    """Synthesize discrete RIS phase shifts to steer an incident wave toward target_angle_deg."""
    if num_elements <= 0:
        raise ValueError("num_elements must be positive.")
    if not (-85.0 <= incident_angle_deg <= 85.0) or not (-85.0 <= target_angle_deg <= 85.0):
        raise ValueError("incident_angle_deg and target_angle_deg must be in [-85, 85].")
    if element_spacing_lambda <= 0:
        raise ValueError("element_spacing_lambda must be positive.")
    if sample_limit <= 0:
        raise ValueError("sample_limit must be positive.")

    q_loss_db = phase_quantization_loss_db(phase_bits)
    theta_i = math.radians(incident_angle_deg)
    theta_r = math.radians(target_angle_deg)
    step_rad = -2.0 * math.pi * element_spacing_lambda * (math.sin(theta_r) - math.sin(theta_i))

    num_states = 0 if phase_bits == 0 else (2**phase_bits)
    count = min(num_elements, sample_limit)
    sample_phases: List[float] = []
    for idx in range(count):
        raw_deg = math.degrees(idx * step_rad) % 360.0
        if num_states > 0:
            grid = 360.0 / num_states
            quant_deg = (round(raw_deg / grid) * grid) % 360.0
            sample_phases.append(round(quant_deg, 2))
        else:
            sample_phases.append(round(raw_deg, 2))

    return RisPhaseProfile(
        num_elements=num_elements,
        incident_angle_deg=round(incident_angle_deg, 2),
        target_angle_deg=round(target_angle_deg, 2),
        phase_bits=phase_bits,
        num_states=num_states,
        phase_step_rad=round(step_rad, 4),
        quantization_loss_db=q_loss_db,
        sample_element_phases_deg=sample_phases,
    )


def evaluate_ris_link(
    carrier_ghz: float,
    num_elements: int = 256,
    tx_ris_dist_m: float = 40.0,
    ris_rx_dist_m: float = 25.0,
    tx_power_dbm: float = 30.0,
    tx_gain_dbi: float = 18.0,
    rx_gain_dbi: float = 12.0,
    bandwidth_mhz: float = 400.0,
    phase_bits: int = 2,
    active_gain_db: float = 0.0,
    direct_path_blocked_db: float = 35.0,
    noise_figure_db: float = 7.0,
) -> RisLinkReport:
    """Evaluate 6G RIS-assisted cascaded link budget and compare against blocked direct path."""
    if carrier_ghz <= 0 or num_elements <= 0:
        raise ValueError("carrier_ghz and num_elements must be positive.")
    if tx_ris_dist_m <= 0 or ris_rx_dist_m <= 0 or bandwidth_mhz <= 0:
        raise ValueError("Distances and bandwidth_mhz must be positive.")
    if active_gain_db < 0 or active_gain_db > 25.0:
        raise ValueError("active_gain_db must be in [0.0, 25.0].")
    if direct_path_blocked_db < 0:
        raise ValueError("direct_path_blocked_db must be non-negative.")

    wavelength_m = _C_M_S / (carrier_ghz * 1e9)
    q_loss_db = phase_quantization_loss_db(phase_bits)

    # Far-field two-hop cascaded FSPL for a single half-wavelength reflecting element:
    # PL_casc_1 = 20*log10(4*pi*d1/lambda) + 20*log10(4*pi*d2/lambda) - 10*log10(pi)
    fspl_1_db = 20.0 * math.log10((4.0 * math.pi * tx_ris_dist_m) / wavelength_m)
    fspl_2_db = 20.0 * math.log10((4.0 * math.pi * ris_rx_dist_m) / wavelength_m)
    cascaded_pl_db = fspl_1_db + fspl_2_db - 10.0 * math.log10(math.pi)

    # Coherent RIS array gain scales as N^2 (20*log10(N)) minus quantization loss
    bf_gain_db = 20.0 * math.log10(num_elements) - q_loss_db
    rx_power_dbm = tx_power_dbm + tx_gain_dbi + rx_gain_dbi + bf_gain_db + active_gain_db - cascaded_pl_db

    # Thermal noise floor; active RIS adds a modest self-noise penalty (3 dB NF overhead)
    active_noise_penalty_db = 3.0 if active_gain_db > 0.0 else 0.0
    noise_dbm = (
        _THERMAL_NOISE_DBM_HZ
        + 10.0 * math.log10(bandwidth_mhz * 1e6)
        + noise_figure_db
        + active_noise_penalty_db
    )
    snr_db = rx_power_dbm - noise_dbm
    snr_lin = 10.0 ** (snr_db / 10.0)
    throughput_gbps = (bandwidth_mhz * 1e6 * math.log2(1.0 + max(snr_lin, 0.0))) / 1e9

    # Baseline direct obstructed path (approximated at d_direct = sqrt(d1^2 + d2^2))
    direct_dist_m = math.hypot(tx_ris_dist_m, ris_rx_dist_m)
    direct_pl_db = 20.0 * math.log10((4.0 * math.pi * direct_dist_m) / wavelength_m) + direct_path_blocked_db
    direct_rx_dbm = tx_power_dbm + tx_gain_dbi + rx_gain_dbi - direct_pl_db
    direct_noise_dbm = _THERMAL_NOISE_DBM_HZ + 10.0 * math.log10(bandwidth_mhz * 1e6) + noise_figure_db
    direct_nlos_snr_db = direct_rx_dbm - direct_noise_dbm
    recovery_gain_db = snr_db - direct_nlos_snr_db

    # Panel power consumption: ~0.5 mW/bit/element for PIN diodes + 4 mW/element if active
    per_elem_mw = max(1, phase_bits) * 0.75 + (4.0 if active_gain_db > 0.0 else 0.0)
    panel_power_mw = num_elements * per_elem_mw

    if recovery_gain_db > 3.0 and snr_db >= 5.0:
        action = "ACTIVATE_RIS_REFLECTION"
    elif snr_db < 5.0 and active_gain_db == 0.0:
        action = "ENABLE_ACTIVE_RIS_OR_INCREASE_ELEMENTS"
    else:
        action = "KEEP_DIRECT_PATH"

    return RisLinkReport(
        carrier_ghz=carrier_ghz,
        num_elements=num_elements,
        phase_bits=phase_bits,
        active_ris=active_gain_db > 0.0,
        cascaded_path_loss_db=round(cascaded_pl_db, 2),
        ris_beamforming_gain_db=round(bf_gain_db, 2),
        quantization_loss_db=q_loss_db,
        rx_power_dbm=round(rx_power_dbm, 2),
        snr_db=round(snr_db, 2),
        shannon_throughput_gbps=round(throughput_gbps, 3),
        direct_nlos_snr_db=round(direct_nlos_snr_db, 2),
        nlos_recovery_gain_db=round(recovery_gain_db, 2),
        panel_power_mw=round(panel_power_mw, 2),
        recommended_action=action,
    )
