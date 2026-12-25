"""6G AI-RAN Cell Sleep-Mode (3GPP Rel-19/20 SM1-SM4) Energy-Saving Optimizer."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, List, Sequence

# Power fraction relative to active load and wake-up latency (ms) per 3GPP sleep mode
SLEEP_MODES: Dict[str, Dict[str, float]] = {
    "ACTIVE": {"power_factor": 1.00, "wakeup_ms": 0.0, "max_prb_load": 1.00},
    "SM1": {"power_factor": 0.72, "wakeup_ms": 0.07, "max_prb_load": 0.35},
    "SM2": {"power_factor": 0.48, "wakeup_ms": 1.0, "max_prb_load": 0.20},
    "SM3": {"power_factor": 0.25, "wakeup_ms": 10.0, "max_prb_load": 0.10},
    "SM4": {"power_factor": 0.10, "wakeup_ms": 100.0, "max_prb_load": 0.03},
}


@dataclass(frozen=True)
class HourlyEnergyPlan:
    """Aggregate 24-hour energy & carbon savings plan for an AI-RAN cell site."""

    cell_id: str
    baseline_kwh: float
    optimized_kwh: float
    saved_kwh: float
    savings_percent: float
    co2_saved_kg: float
    hourly_modes: List[str]

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def select_sleep_mode(prb_utilization: float, max_wakeup_ms: float = 10.0) -> str:
    """Choose the deepest eligible 3GPP sleep mode satisfying traffic & latency SLAs."""
    if not (0.0 <= prb_utilization <= 1.0):
        raise ValueError("prb_utilization must be in [0.0, 1.0].")
    if max_wakeup_ms < 0.0:
        raise ValueError("max_wakeup_ms must be non-negative.")

    for mode in ("SM4", "SM3", "SM2", "SM1"):
        spec = SLEEP_MODES[mode]
        if prb_utilization <= spec["max_prb_load"] and spec["wakeup_ms"] <= max_wakeup_ms:
            return mode
    return "ACTIVE"


def optimize_cell_energy(
    cell_id: str,
    hourly_prb_loads: Sequence[float],
    peak_power_kw: float = 1.8,
    max_wakeup_ms: float = 10.0,
    grid_kg_co2_per_kwh: float = 0.38,
) -> HourlyEnergyPlan:
    """Simulate hourly cell power consumption with dynamic AI-RAN sleep-mode switching."""
    if not hourly_prb_loads:
        raise ValueError("hourly_prb_loads cannot be empty.")
    if peak_power_kw <= 0 or grid_kg_co2_per_kwh < 0:
        raise ValueError("peak_power_kw > 0 and grid_kg_co2_per_kwh >= 0 required.")

    baseline_kwh = 0.0
    optimized_kwh = 0.0
    modes: List[str] = []

    for load in hourly_prb_loads:
        mode = select_sleep_mode(load, max_wakeup_ms=max_wakeup_ms)
        modes.append(mode)
        # Baseline linear load-dependent power model: 55% static + 45% dynamic
        base_kw = peak_power_kw * (0.55 + 0.45 * load)
        opt_kw = peak_power_kw * SLEEP_MODES[mode]["power_factor"] if mode != "ACTIVE" else base_kw
        baseline_kwh += base_kw
        optimized_kwh += min(base_kw, opt_kw)

    saved = max(0.0, baseline_kwh - optimized_kwh)
    pct = (100.0 * saved / baseline_kwh) if baseline_kwh > 0 else 0.0
    return HourlyEnergyPlan(
        cell_id=cell_id,
        baseline_kwh=round(baseline_kwh, 3),
        optimized_kwh=round(optimized_kwh, 3),
        saved_kwh=round(saved, 3),
        savings_percent=round(pct, 2),
        co2_saved_kg=round(saved * grid_kg_co2_per_kwh, 3),
        hourly_modes=modes,
    )
