"""6G Joint Sensing & Communications (ISAC) radar resolution, CRLB, and tradeoff analyzer."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Dict

_C_M_S = 299_792_458.0


@dataclass(frozen=True)
class IsacLinkReport:
    """ISAC joint radar-communications performance metrics."""

    carrier_ghz: float
    bandwidth_mhz: float
    sensing_duty_ratio: float
    range_resolution_m: float
    velocity_resolution_m_s: float
    crlb_range_std_m: float
    comm_capacity_gbps: float
    isac_pareto_index: float

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)


def analyze_isac_link(
    carrier_ghz: float,
    bandwidth_mhz: float,
    cpi_ms: float = 10.0,
    snr_db: float = 15.0,
    sensing_duty_ratio: float = 0.25,
) -> IsacLinkReport:
    """Evaluate 6G ISAC radar range/velocity resolution, CRLB std, and comm capacity."""
    if carrier_ghz <= 0 or bandwidth_mhz <= 0 or cpi_ms <= 0:
        raise ValueError("carrier_ghz, bandwidth_mhz, and cpi_ms must be positive.")
    if not (0.0 < sensing_duty_ratio < 1.0):
        raise ValueError("sensing_duty_ratio must lie strictly in (0.0, 1.0).")

    bw_hz = bandwidth_mhz * 1e6
    carrier_hz = carrier_ghz * 1e9
    wavelength_m = _C_M_S / carrier_hz
    cpi_s = cpi_ms / 1000.0
    snr_lin = 10.0 ** (snr_db / 10.0)

    range_res_m = _C_M_S / (2.0 * bw_hz)
    vel_res_m_s = wavelength_m / (2.0 * cpi_s)

    # Approximate CRLB range standard deviation scales as range_res / sqrt(8 * pi^2 * SNR * duty)
    crlb_range_m = range_res_m / math.sqrt(max(8.0 * (math.pi ** 2) * snr_lin * sensing_duty_ratio, 1e-12))

    # Shannon capacity allocated to communication fraction (1 - sensing_duty_ratio)
    comm_gbps = ((1.0 - sensing_duty_ratio) * bw_hz * math.log2(1.0 + snr_lin)) / 1e9
    pareto_idx = comm_gbps / max(crlb_range_m, 1e-6)

    return IsacLinkReport(
        carrier_ghz=carrier_ghz,
        bandwidth_mhz=bandwidth_mhz,
        sensing_duty_ratio=round(sensing_duty_ratio, 3),
        range_resolution_m=round(range_res_m, 4),
        velocity_resolution_m_s=round(vel_res_m_s, 4),
        crlb_range_std_m=round(crlb_range_m, 5),
        comm_capacity_gbps=round(comm_gbps, 3),
        isac_pareto_index=round(pareto_idx, 2),
    )
