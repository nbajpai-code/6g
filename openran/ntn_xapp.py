"""
3GPP Rel-20 Non-Terrestrial Network (NTN) LEO Satellite Handover & Doppler xApp (v1.2.0).

Models LEO satellite elevation-angle fade, Ka/S-band Doppler shift, slant-range
propagation RTT, and conditional time/elevation-triggered beam handovers for
6G terrestrial-NTN integrated Open RAN deployments.

Zero extra dependencies (Python stdlib only).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple
import uuid

from openran.models import E2ControlAction, O1Alarm

SPEED_OF_LIGHT_MPS = 299_792_458.0
EARTH_RADIUS_KM = 6_371.0


@dataclass(frozen=True)
class NtnSatelliteLink:
    sat_id: str
    node_id: str
    cell_id: str
    altitude_km: float
    elevation_deg: float
    radial_velocity_mps: float  # line-of-sight velocity (m/s)
    carrier_freq_ghz: float = 20.0  # Ka-band default (20 GHz)
    sinr_db: float = 12.0
    backup_sat_id: Optional[str] = None
    backup_elevation_deg: float = 0.0


def compute_slant_range_km(altitude_km: float, elevation_deg: float) -> float:
    """Compute Earth-to-satellite slant range (km) from altitude and elevation angle."""
    elev_rad = math.radians(max(0.0, min(90.0, elevation_deg)))
    r = EARTH_RADIUS_KM
    h = max(100.0, altitude_km)
    slant = -r * math.sin(elev_rad) + math.sqrt(
        (r * math.sin(elev_rad)) ** 2 + 2.0 * r * h + h * h
    )
    return round(slant, 2)


def compute_propagation_rtt_ms(slant_range_km: float) -> float:
    """Two-way free-space propagation round-trip time in milliseconds."""
    one_way_sec = (slant_range_km * 1000.0) / SPEED_OF_LIGHT_MPS
    return round(one_way_sec * 2.0 * 1000.0, 3)


def compute_doppler_shift_hz(carrier_freq_ghz: float, radial_velocity_mps: float) -> float:
    """Compute first-order Doppler frequency shift in Hz."""
    carrier_hz = carrier_freq_ghz * 1e9
    return round((radial_velocity_mps / SPEED_OF_LIGHT_MPS) * carrier_hz, 2)


class NtnBeamHandoverXApp:
    """3GPP Rel-20 NTN Near-RT RIC xApp for LEO beam switching and Doppler pre-compensation."""

    name = "NtnBeamHandoverXApp"
    priority = 88

    def evaluate_ntn_links(
        self,
        links: Sequence[NtnSatelliteLink],
        *,
        min_elevation_deg: float = 20.0,
        max_uncompensated_doppler_khz: float = 50.0,
    ) -> Tuple[List[E2ControlAction], List[O1Alarm], List[Dict[str, Any]]]:
        actions: List[E2ControlAction] = []
        alarms: List[O1Alarm] = []
        telemetry: List[Dict[str, Any]] = []

        for link in links:
            slant_km = compute_slant_range_km(link.altitude_km, link.elevation_deg)
            rtt_ms = compute_propagation_rtt_ms(slant_km)
            doppler_hz = compute_doppler_shift_hz(link.carrier_freq_ghz, link.radial_velocity_mps)
            doppler_khz = round(abs(doppler_hz) / 1000.0, 3)

            link_diag: Dict[str, Any] = {
                **asdict(link),
                "slant_range_km": slant_km,
                "propagation_rtt_ms": rtt_ms,
                "doppler_shift_hz": doppler_hz,
                "doppler_abs_khz": doppler_khz,
                "handover_triggered": False,
                "doppler_comp_triggered": False,
            }

            # 1. Elevation-triggered conditional NTN handover
            if link.elevation_deg < min_elevation_deg:
                if link.backup_sat_id and link.backup_elevation_deg >= min_elevation_deg:
                    link_diag["handover_triggered"] = True
                    actions.append(
                        E2ControlAction(
                            control_id=f"RC-NTN-HO-{uuid.uuid4().hex[:6].upper()}",
                            xapp_name=self.name,
                            node_id=link.node_id,
                            cell_id=link.cell_id,
                            action_type="CONTROL_NTN_BEAM_HANDOVER",
                            parameters={
                                "source_sat_id": link.sat_id,
                                "target_sat_id": link.backup_sat_id,
                                "target_elevation_deg": link.backup_elevation_deg,
                                "handover_mode": "conditional_time_elevation_cho",
                            },
                            priority=self.priority,
                            reason=(
                                f"LEO {link.sat_id} elevation {link.elevation_deg:.1f}deg < {min_elevation_deg:.1f}deg; "
                                f"switching feeder/service beam to {link.backup_sat_id} ({link.backup_elevation_deg:.1f}deg)."
                            ),
                        )
                    )
                else:
                    alarms.append(
                        O1Alarm(
                            alarm_id=f"ALM-NTN-{uuid.uuid4().hex[:6].upper()}",
                            source_node_id=link.node_id,
                            severity="CRITICAL",
                            alarm_type="NTN_LINK_BLACKOUT_RISK",
                            description=(
                                f"LEO {link.sat_id} descending ({link.elevation_deg:.1f}deg) with no "
                                f"backup satellite >= {min_elevation_deg:.1f}deg."
                            ),
                        )
                    )

            # 2. High-velocity LEO Doppler pre-compensation
            if doppler_khz >= max_uncompensated_doppler_khz:
                link_diag["doppler_comp_triggered"] = True
                actions.append(
                    E2ControlAction(
                        control_id=f"RC-NTN-DOP-{uuid.uuid4().hex[:6].upper()}",
                        xapp_name=self.name,
                        node_id=link.node_id,
                        cell_id=link.cell_id,
                        action_type="CONTROL_NTN_DOPPLER_COMP",
                        parameters={
                            "sat_id": link.sat_id,
                            "compensation_hz": -doppler_hz,
                            "propagation_rtt_ms": rtt_ms,
                        },
                        priority=self.priority - 5,
                        reason=(
                            f"Ka/S-band Doppler shift {doppler_khz:.1f} kHz >= {max_uncompensated_doppler_khz:.1f} kHz; "
                            f"applying feeder pre-compensation ({-doppler_hz:+.1f} Hz)."
                        ),
                    )
                )

            telemetry.append(link_diag)

        return actions, alarms, telemetry


def sample_ntn_pass() -> List[NtnSatelliteLink]:
    """Representative 3GPP Rel-20 6G LEO satellite pass for offline benchmarking & demos."""
    return [
        NtnSatelliteLink(
            sat_id="LEO-6G-104",
            node_id="E2-NTN-SAT-01",
            cell_id="CELL-NTN-BEAM-14",
            altitude_km=550.0,
            elevation_deg=14.5,
            radial_velocity_mps=5400.0,
            carrier_freq_ghz=20.0,
            sinr_db=6.8,
            backup_sat_id="LEO-6G-105",
            backup_elevation_deg=52.0,
        ),
        NtnSatelliteLink(
            sat_id="LEO-6G-209",
            node_id="E2-NTN-SAT-02",
            cell_id="CELL-NTN-BEAM-22",
            altitude_km=600.0,
            elevation_deg=64.0,
            radial_velocity_mps=1200.0,
            carrier_freq_ghz=2.2,
            sinr_db=16.2,
        ),
    ]
