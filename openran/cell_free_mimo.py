"""6G Cell-Free Massive MIMO (CF-mMIMO) User-Centric Cluster & Fronthaul Optimizer.

Models distributed user-centric 6G Cell-Free Massive MIMO over O-RAN Option 7.2x
fronthaul:
- Distributed O-RU Access Point (AP) grid with 3GPP UMi large-scale path loss
- Dynamic user-centric AP clustering (top-K serving APs per UE)
- Coherent MR (Maximum Ratio) vs L-MMSE (Local MMSE) combining SINR, spectral
  efficiency, and pilot-contamination degradation
- Cell-edge (5th-percentile) spectral-efficiency gain vs traditional cellular
- eCPRI / Option 7.2x fronthaul bandwidth budget per AP and CPU aggregate load
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Dict, List, Tuple

_THERMAL_NOISE_DBM_HZ = -174.0


@dataclass(frozen=True)
class CfMimoReport:
    """6G Cell-Free Massive MIMO performance and fronthaul budget report."""

    carrier_ghz: float
    bandwidth_mhz: float
    num_aps: int
    antennas_per_ap: int
    num_ues: int
    cluster_size_k: int
    combining_scheme: str
    pilot_length: int
    pilot_contamination_penalty_db: float
    mean_spectral_efficiency_bps_hz: float
    cell_edge_5th_pct_se_bps_hz: float
    cellular_baseline_5th_pct_se_bps_hz: float
    cell_edge_gain_x: float
    aggregate_throughput_gbps: float
    fronthaul_per_ap_gbps: float
    total_cpu_fronthaul_gbps: float
    meets_fronthaul_sla: bool
    recommended_action: str

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def _generate_ap_grid(num_aps: int, area_side_m: float) -> List[Tuple[float, float]]:
    """Deterministic uniform 2D grid of distributed O-RU Access Points."""
    cols = max(1, int(math.ceil(math.sqrt(num_aps))))
    rows = max(1, int(math.ceil(num_aps / cols)))
    dx = area_side_m / cols
    dy = area_side_m / rows
    coords: List[Tuple[float, float]] = []
    for idx in range(num_aps):
        r = idx // cols
        c = idx % cols
        coords.append(((c + 0.5) * dx, (r + 0.5) * dy))
    return coords


def _generate_ue_positions(num_ues: int, area_side_m: float) -> List[Tuple[float, float]]:
    """Deterministic low-discrepancy (golden-ratio Halton-like) UE layout."""
    phi = 0.6180339887498949
    phi2 = 0.3819660112501051
    positions: List[Tuple[float, float]] = []
    for i in range(1, num_ues + 1):
        x = ((i * phi) % 1.0) * area_side_m
        y = ((i * phi2 + 0.17 * i) % 1.0) * area_side_m
        positions.append((x, y))
    return positions


def _large_scale_gain_linear(dist_3d_m: float, carrier_ghz: float) -> float:
    """3GPP TR 38.901 UMi-style large-scale path loss converted to linear gain."""
    d = max(dist_3d_m, 10.0)
    pl_db = 32.4 + 20.0 * math.log10(carrier_ghz) + 31.9 * math.log10(d)
    return 10.0 ** (-pl_db / 10.0)


def evaluate_cell_free_mimo(
    carrier_ghz: float = 12.0,
    bandwidth_mhz: float = 200.0,
    num_aps: int = 16,
    antennas_per_ap: int = 4,
    num_ues: int = 12,
    cluster_size_k: int = 4,
    area_side_m: float = 400.0,
    ap_height_m: float = 10.0,
    ue_tx_power_dbm: float = 20.0,
    combining_scheme: str = "L_MMSE",
    pilot_length: int = 16,
    fronthaul_cap_gbps_per_ap: float = 25.0,
    iq_bitwidth: int = 16,
    noise_figure_db: float = 7.0,
) -> CfMimoReport:
    """Evaluate 6G user-centric Cell-Free Massive MIMO SE, cell-edge gain, and fronthaul."""
    if carrier_ghz <= 0 or bandwidth_mhz <= 0:
        raise ValueError("carrier_ghz and bandwidth_mhz must be positive.")
    if num_aps <= 0 or antennas_per_ap <= 0 or num_ues <= 0:
        raise ValueError("num_aps, antennas_per_ap, and num_ues must be positive.")
    if cluster_size_k <= 0 or cluster_size_k > num_aps:
        raise ValueError("cluster_size_k must be in [1, num_aps].")
    if area_side_m <= 0 or pilot_length <= 0 or fronthaul_cap_gbps_per_ap <= 0:
        raise ValueError("area_side_m, pilot_length, and fronthaul_cap_gbps_per_ap must be positive.")
    if iq_bitwidth < 8 or iq_bitwidth > 32:
        raise ValueError("iq_bitwidth must be in [8, 32].")

    scheme = combining_scheme.upper()
    if scheme not in ("MR", "L_MMSE"):
        raise ValueError("combining_scheme must be 'MR' or 'L_MMSE'.")

    ap_coords = _generate_ap_grid(num_aps, area_side_m)
    ue_coords = _generate_ue_positions(num_ues, area_side_m)

    tx_power_w = 10.0 ** ((ue_tx_power_dbm - 30.0) / 10.0)
    noise_dbm = _THERMAL_NOISE_DBM_HZ + 10.0 * math.log10(bandwidth_mhz * 1e6) + noise_figure_db
    noise_w = 10.0 ** ((noise_dbm - 30.0) / 10.0)

    # Pilot contamination factor when num_ues > pilot_length (non-orthogonal pilot reuse)
    pilot_reuse_ratio = max(1.0, num_ues / float(pilot_length))
    pilot_contam_penalty_db = 0.0 if pilot_reuse_ratio <= 1.0 else round(3.5 * math.log2(pilot_reuse_ratio), 2)
    pilot_contam_lin = 10.0 ** (pilot_contam_penalty_db / 10.0)

    # Interference suppression factor: L-MMSE suppresses intra-cluster interference much better than MR
    interf_suppression = 0.18 if scheme == "L_MMSE" else 0.75

    # Precompute beta[ue][ap] large-scale channel gains
    betas: List[List[float]] = []
    for ux, uy in ue_coords:
        row: List[float] = []
        for ax, ay in ap_coords:
            d3d = math.sqrt((ux - ax) ** 2 + (uy - ay) ** 2 + ap_height_m**2)
            row.append(_large_scale_gain_linear(d3d, carrier_ghz))
        betas.append(row)

    # Per-UE user-centric clustering (top-K APs) vs single-AP cellular baseline
    cf_ses: List[float] = []
    cell_ses: List[float] = []
    # Pre-log coherence overhead: (1 - tau_p / tau_c), assume coherence block tau_c = 200 samples
    tau_c = max(200.0, pilot_length * 2.0)
    prelog = max(0.5, 1.0 - (pilot_length / tau_c))

    for u in range(num_ues):
        ranked_aps = sorted(range(num_aps), key=lambda a: betas[u][a], reverse=True)
        serving_aps = ranked_aps[:cluster_size_k]

        # Coherent signal power scales with (M * sum(beta))^2; noise scales with M * sum(beta)
        sig_sum = sum(betas[u][a] for a in serving_aps)
        desired_power = tx_power_w * (antennas_per_ap * sig_sum) ** 2

        # Multi-user interference across the serving cluster
        interf_power = 0.0
        for other in range(num_ues):
            if other == u:
                continue
            cross = sum(betas[u][a] * betas[other][a] for a in serving_aps)
            interf_power += tx_power_w * antennas_per_ap * cross * interf_suppression * pilot_contam_lin

        noise_term = noise_w * antennas_per_ap * sig_sum
        cf_sinr = desired_power / max(interf_power + noise_term, 1e-30)
        cf_ses.append(prelog * math.log2(1.0 + cf_sinr))

        # Single-AP cellular baseline (only strongest AP serves the UE, no cooperative combining)
        best_ap = ranked_aps[0]
        cell_desired = tx_power_w * (antennas_per_ap * betas[u][best_ap]) ** 2
        cell_interf = 0.0
        for other in range(num_ues):
            if other == u:
                continue
            cell_interf += (
                tx_power_w
                * antennas_per_ap
                * betas[u][best_ap]
                * betas[other][best_ap]
                * 0.85
                * pilot_contam_lin
            )
        cell_noise = noise_w * antennas_per_ap * betas[u][best_ap]
        cell_sinr = cell_desired / max(cell_interf + cell_noise, 1e-30)
        cell_ses.append(prelog * math.log2(1.0 + cell_sinr))

    cf_ses_sorted = sorted(cf_ses)
    cell_ses_sorted = sorted(cell_ses)
    edge_idx = max(0, int(math.floor(0.05 * len(cf_ses_sorted))))

    mean_se = sum(cf_ses) / len(cf_ses)
    cf_edge_se = cf_ses_sorted[edge_idx]
    cell_edge_se = cell_ses_sorted[edge_idx]
    edge_gain_x = cf_edge_se / max(cell_edge_se, 1e-6)
    agg_throughput_gbps = (sum(cf_ses) * bandwidth_mhz * 1e6) / 1e9

    # Option 7.2x eCPRI fronthaul rate per AP:
    # Effective active subcarrier ratio ~0.85, 2 (I+Q) * iq_bitwidth * antennas * cluster load factor
    avg_ues_per_ap = (num_ues * cluster_size_k) / float(num_aps)
    load_factor = min(1.0, avg_ues_per_ap / max(1.0, float(antennas_per_ap)))
    fh_per_ap_gbps = (
        bandwidth_mhz * 1e6 * 0.85 * 2.0 * iq_bitwidth * antennas_per_ap * (0.45 + 0.55 * load_factor)
    ) / 1e9
    total_fh_gbps = fh_per_ap_gbps * num_aps
    meets_fh_sla = fh_per_ap_gbps <= fronthaul_cap_gbps_per_ap

    if not meets_fh_sla:
        action = "UPGRADE_FRONTHAUL_OR_PRUNE_CLUSTER"
    elif pilot_contam_penalty_db >= 2.0:
        action = "INCREASE_PILOT_LENGTH_TO_REDUCE_CONTAMINATION"
    else:
        action = "DEPLOY_USER_CENTRIC_CF_MMIMO"

    return CfMimoReport(
        carrier_ghz=round(carrier_ghz, 2),
        bandwidth_mhz=round(bandwidth_mhz, 2),
        num_aps=num_aps,
        antennas_per_ap=antennas_per_ap,
        num_ues=num_ues,
        cluster_size_k=cluster_size_k,
        combining_scheme=scheme,
        pilot_length=pilot_length,
        pilot_contamination_penalty_db=pilot_contam_penalty_db,
        mean_spectral_efficiency_bps_hz=round(mean_se, 3),
        cell_edge_5th_pct_se_bps_hz=round(cf_edge_se, 3),
        cellular_baseline_5th_pct_se_bps_hz=round(cell_edge_se, 3),
        cell_edge_gain_x=round(edge_gain_x, 3),
        aggregate_throughput_gbps=round(agg_throughput_gbps, 3),
        fronthaul_per_ap_gbps=round(fh_per_ap_gbps, 3),
        total_cpu_fronthaul_gbps=round(total_fh_gbps, 3),
        meets_fronthaul_sla=meets_fh_sla,
        recommended_action=action,
    )
