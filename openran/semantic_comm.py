"""6G AI-Native Semantic Communications & Goal-Oriented Compression Engine.

Models ITU-R IMT-2030 / 3GPP Rel-20 AI-Native semantic air-interface links:
- Task-aware semantic compression ratios for 6G XR, Digital Twin, V2X, and Voice
- Graceful semantic fidelity degradation at low SNR vs sharp Shannon/LDPC cliff
- Effective equivalent semantic throughput, bandwidth savings, and E2E latency SLA
- Automatic mode selection: PURE_SEMANTIC, HYBRID_SEMANTIC, BIT_LEVEL, or FALLBACK
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Dict

# Task profiles: raw demand (Gbps), semantic compression factor, semantic/bit SNR cliff (dB),
# and neural encoder+decoder processing latency (ms)
SEMANTIC_PROFILES: Dict[str, Dict[str, float]] = {
    "HOLOGRAPHIC_XR": {
        "raw_rate_gbps": 12.0,
        "compression_ratio": 8.5,
        "semantic_snr_midpoint_db": -2.0,
        "bit_snr_cliff_db": 6.0,
        "codec_latency_ms": 1.4,
    },
    "DIGITAL_TWIN_TELEMETRY": {
        "raw_rate_gbps": 1.5,
        "compression_ratio": 12.0,
        "semantic_snr_midpoint_db": -4.0,
        "bit_snr_cliff_db": 4.5,
        "codec_latency_ms": 0.8,
    },
    "AUTONOMOUS_V2X": {
        "raw_rate_gbps": 0.8,
        "compression_ratio": 10.0,
        "semantic_snr_midpoint_db": -3.5,
        "bit_snr_cliff_db": 5.0,
        "codec_latency_ms": 0.6,
    },
    "VOICE_NEURAL_CODEC": {
        "raw_rate_gbps": 0.064,
        "compression_ratio": 16.0,
        "semantic_snr_midpoint_db": -5.5,
        "bit_snr_cliff_db": 3.5,
        "codec_latency_ms": 1.2,
    },
}


@dataclass(frozen=True)
class SemanticLinkReport:
    """6G AI-native semantic communication vs traditional bit-level comparison."""

    task_type: str
    snr_db: float
    bandwidth_mhz: float
    compression_ratio: float
    bandwidth_savings_pct: float
    semantic_fidelity: float
    bit_level_fidelity: float
    cliff_advantage_pct: float
    shannon_bit_capacity_gbps: float
    effective_semantic_gbps: float
    e2e_latency_ms: float
    meets_latency_sla: bool
    selected_mode: str

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def evaluate_semantic_link(
    task_type: str,
    snr_db: float,
    bandwidth_mhz: float = 100.0,
    max_latency_ms: float = 5.0,
    semantic_fidelity_target: float = 0.90,
) -> SemanticLinkReport:
    """Evaluate 6G semantic vs traditional bit-level transmission for a target task."""
    key = task_type.upper()
    if key not in SEMANTIC_PROFILES:
        valid = ", ".join(sorted(SEMANTIC_PROFILES))
        raise ValueError(f"Unsupported task_type '{task_type}'. Choose from: {valid}.")
    if bandwidth_mhz <= 0 or max_latency_ms <= 0:
        raise ValueError("bandwidth_mhz and max_latency_ms must be positive.")
    if not (0.0 < semantic_fidelity_target <= 1.0):
        raise ValueError("semantic_fidelity_target must be in (0.0, 1.0].")

    profile = SEMANTIC_PROFILES[key]
    comp_ratio = profile["compression_ratio"]
    bw_savings_pct = (1.0 - 1.0 / comp_ratio) * 100.0

    # Smooth semantic degradation curve vs steep traditional bit-level LDPC cliff
    sem_fidelity = _sigmoid(0.45 * (snr_db - profile["semantic_snr_midpoint_db"]))
    bit_fidelity = _sigmoid(1.35 * (snr_db - profile["bit_snr_cliff_db"]))
    cliff_advantage_pct = (sem_fidelity - bit_fidelity) * 100.0

    # Physical Shannon capacity and effective semantic-equivalent rate
    snr_lin = 10.0 ** (snr_db / 10.0)
    shannon_gbps = (bandwidth_mhz * 1e6 * math.log2(1.0 + max(snr_lin, 0.0))) / 1e9
    effective_sem_gbps = shannon_gbps * comp_ratio * sem_fidelity

    # E2E latency: neural semantic codec + air-interface serialization (compressed frame)
    air_ms = 0.25 + (profile["raw_rate_gbps"] / comp_ratio) / max(shannon_gbps, 1e-3) * 0.5
    e2e_ms = profile["codec_latency_ms"] + min(air_ms, 50.0)
    meets_sla = e2e_ms <= max_latency_ms

    # Mode selection policy
    if not meets_sla:
        mode = "BIT_LEVEL" if bit_fidelity >= semantic_fidelity_target else "DEGRADED_FALLBACK"
    elif bit_fidelity >= 0.98 and shannon_gbps >= profile["raw_rate_gbps"]:
        mode = "BIT_LEVEL"
    elif sem_fidelity >= semantic_fidelity_target and bit_fidelity < semantic_fidelity_target:
        mode = "PURE_SEMANTIC"
    elif sem_fidelity >= 0.75:
        mode = "HYBRID_SEMANTIC"
    else:
        mode = "DEGRADED_FALLBACK"

    return SemanticLinkReport(
        task_type=key,
        snr_db=round(snr_db, 2),
        bandwidth_mhz=round(bandwidth_mhz, 2),
        compression_ratio=round(comp_ratio, 2),
        bandwidth_savings_pct=round(bw_savings_pct, 2),
        semantic_fidelity=round(sem_fidelity, 4),
        bit_level_fidelity=round(bit_fidelity, 4),
        cliff_advantage_pct=round(cliff_advantage_pct, 2),
        shannon_bit_capacity_gbps=round(shannon_gbps, 3),
        effective_semantic_gbps=round(effective_sem_gbps, 3),
        e2e_latency_ms=round(e2e_ms, 3),
        meets_latency_sla=meets_sla,
        selected_mode=mode,
    )
