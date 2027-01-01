"""6G Post-Quantum Cryptography (PQC) O-RAN WG11 Readiness & Handshake Budget Analyzer.

Models NIST FIPS 203 (ML-KEM) and FIPS 204 (ML-DSA) quantum-safe key exchange and
authentication across O-RAN Alliance WG11 / 3GPP Rel-20 control and management planes:
- Exact NIST FIPS 203/204 public key, ciphertext, and signature wire sizes (bytes)
- Hybrid classical+PQC (X25519+ML-KEM-768) vs pure PQC negotiation budgets
- O-RAN interface latency SLA verification (E2, A1, O1, O2, F1_C, OPEN_FRONTHAUL_M_PLANE)
- MTU fragmentation overhead, handshake latency (ms), and HNDL quantum risk scoring
- Deterministic SHA-256 attestation digest for WG11 zero-trust audit logs
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from typing import Dict

# NIST FIPS 203 (ML-KEM) & Hybrid KEM parameter sets:
# pubkey_bytes, ciphertext_bytes, cpu_ms (keygen + encaps + decaps on server x86/ARM), nist_level
KEM_PROFILES: Dict[str, Dict[str, float]] = {
    "X25519_CLASSICAL": {
        "pubkey_bytes": 32,
        "ciphertext_bytes": 32,
        "cpu_ms": 0.12,
        "nist_level": 0,
        "quantum_safe": 0,
    },
    "ML-KEM-512": {
        "pubkey_bytes": 800,
        "ciphertext_bytes": 768,
        "cpu_ms": 0.18,
        "nist_level": 1,
        "quantum_safe": 1,
    },
    "ML-KEM-768": {
        "pubkey_bytes": 1184,
        "ciphertext_bytes": 1088,
        "cpu_ms": 0.26,
        "nist_level": 3,
        "quantum_safe": 1,
    },
    "ML-KEM-1024": {
        "pubkey_bytes": 1568,
        "ciphertext_bytes": 1568,
        "cpu_ms": 0.36,
        "nist_level": 5,
        "quantum_safe": 1,
    },
    "X25519+ML-KEM-768": {
        "pubkey_bytes": 1216,
        "ciphertext_bytes": 1120,
        "cpu_ms": 0.38,
        "nist_level": 3,
        "quantum_safe": 1,
    },
}

# NIST FIPS 204 (ML-DSA) & classical signature parameter sets:
# pubkey_bytes, sig_bytes, cpu_ms (sign + verify), nist_level
SIG_PROFILES: Dict[str, Dict[str, float]] = {
    "ECDSA-P256": {
        "pubkey_bytes": 64,
        "sig_bytes": 64,
        "cpu_ms": 0.15,
        "nist_level": 0,
        "quantum_safe": 0,
    },
    "ML-DSA-44": {
        "pubkey_bytes": 1312,
        "sig_bytes": 2420,
        "cpu_ms": 0.55,
        "nist_level": 2,
        "quantum_safe": 1,
    },
    "ML-DSA-65": {
        "pubkey_bytes": 1952,
        "sig_bytes": 3309,
        "cpu_ms": 0.85,
        "nist_level": 3,
        "quantum_safe": 1,
    },
    "ML-DSA-87": {
        "pubkey_bytes": 2592,
        "sig_bytes": 4627,
        "cpu_ms": 1.25,
        "nist_level": 5,
        "quantum_safe": 1,
    },
}

# O-RAN WG11 interface handshake latency budgets (ms) and baseline 1-RTT transport delay (ms)
ORAN_INTERFACE_SLAS: Dict[str, Dict[str, float]] = {
    "E2": {"max_handshake_ms": 10.0, "base_rtt_ms": 1.5, "link_gbps": 10.0},
    "A1": {"max_handshake_ms": 50.0, "base_rtt_ms": 4.0, "link_gbps": 10.0},
    "O1": {"max_handshake_ms": 100.0, "base_rtt_ms": 8.0, "link_gbps": 1.0},
    "O2": {"max_handshake_ms": 80.0, "base_rtt_ms": 6.0, "link_gbps": 10.0},
    "F1_C": {"max_handshake_ms": 12.0, "base_rtt_ms": 2.0, "link_gbps": 25.0},
    "OPEN_FRONTHAUL_M_PLANE": {"max_handshake_ms": 5.0, "base_rtt_ms": 0.5, "link_gbps": 25.0},
}


@dataclass(frozen=True)
class PqcAssessmentReport:
    """6G O-RAN WG11 Post-Quantum Cryptography handshake and compliance report."""

    interface: str
    kem_algorithm: str
    sig_algorithm: str
    nist_security_level: int
    quantum_safe: bool
    handshake_bytes: int
    mtu_bytes: int
    estimated_packets: int
    crypto_cpu_ms: float
    total_handshake_ms: float
    interface_sla_ms: float
    meets_latency_sla: bool
    hndl_risk_score: float
    wg11_posture: str
    policy_digest_sha256: str

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def assess_pqc_wg11(
    interface: str = "E2",
    kem_algorithm: str = "X25519+ML-KEM-768",
    sig_algorithm: str = "ML-DSA-65",
    mtu_bytes: int = 1500,
    cert_chain_depth: int = 2,
    rtt_override_ms: float | None = None,
) -> PqcAssessmentReport:
    """Assess NIST PQC TLS 1.3 / IPsec handshake overhead against O-RAN WG11 interface SLAs."""
    iface_key = interface.upper()
    if iface_key not in ORAN_INTERFACE_SLAS:
        valid = ", ".join(sorted(ORAN_INTERFACE_SLAS))
        raise ValueError(f"Unsupported interface '{interface}'. Choose from: {valid}.")

    kem_key = kem_algorithm.upper()
    if kem_key not in KEM_PROFILES:
        valid = ", ".join(sorted(KEM_PROFILES))
        raise ValueError(f"Unsupported kem_algorithm '{kem_algorithm}'. Choose from: {valid}.")

    sig_key = sig_algorithm.upper()
    if sig_key not in SIG_PROFILES:
        valid = ", ".join(sorted(SIG_PROFILES))
        raise ValueError(f"Unsupported sig_algorithm '{sig_algorithm}'. Choose from: {valid}.")

    if mtu_bytes < 576 or mtu_bytes > 9000:
        raise ValueError("mtu_bytes must be in [576, 9000].")
    if cert_chain_depth < 1 or cert_chain_depth > 5:
        raise ValueError("cert_chain_depth must be in [1, 5].")
    if rtt_override_ms is not None and rtt_override_ms <= 0:
        raise ValueError("rtt_override_ms must be positive when provided.")

    kem = KEM_PROFILES[kem_key]
    sig = SIG_PROFILES[sig_key]
    sla = ORAN_INTERFACE_SLAS[iface_key]

    # Mutual TLS 1.3 handshake wire bytes:
    # KEM pk + ct + mutual cert chain (cert_chain_depth * (pk + sig)) + 2 handshake sigs + 512B TLS framing
    handshake_bytes = int(
        kem["pubkey_bytes"]
        + kem["ciphertext_bytes"]
        + (2 * cert_chain_depth) * (sig["pubkey_bytes"] + sig["sig_bytes"])
        + 2 * sig["sig_bytes"]
        + 512
    )
    payload_per_pkt = max(mtu_bytes - 60, 512)
    est_packets = int(math.ceil(handshake_bytes / payload_per_pkt))

    # Total crypto CPU time (KEM + mutual cert verification + 2 handshake sign/verify ops)
    crypto_cpu_ms = kem["cpu_ms"] + (cert_chain_depth + 1) * sig["cpu_ms"]

    # Transport delay: 1.5 RTT for mTLS 1.3 + serialization + minor reassembly penalty per extra packet
    rtt_ms = float(rtt_override_ms) if rtt_override_ms is not None else sla["base_rtt_ms"]
    serialization_ms = (handshake_bytes * 8.0) / (sla["link_gbps"] * 1e6)
    reassembly_ms = max(0, est_packets - 2) * 0.04
    total_handshake_ms = 1.5 * rtt_ms + crypto_cpu_ms + serialization_ms + reassembly_ms

    meets_sla = total_handshake_ms <= sla["max_handshake_ms"]
    is_kem_pqc = bool(kem["quantum_safe"])
    is_sig_pqc = bool(sig["quantum_safe"])
    quantum_safe = is_kem_pqc and is_sig_pqc
    nist_level = int(min(kem["nist_level"], sig["nist_level"])) if quantum_safe else 0

    # Harvest-Now-Decrypt-Later (HNDL) risk score in [0.0, 1.0] (lower is better)
    if quantum_safe:
        hndl_risk = round(max(0.02, 0.15 - 0.025 * nist_level), 3)
    elif is_kem_pqc and not is_sig_pqc:
        hndl_risk = 0.35
    elif not is_kem_pqc and is_sig_pqc:
        hndl_risk = 0.78
    else:
        hndl_risk = 0.95

    if quantum_safe and meets_sla:
        posture = "QUANTUM_SAFE_COMPLIANT"
    elif not meets_sla:
        posture = "SLA_BUDGET_EXCEEDED"
    else:
        posture = "HYBRID_TRANSITION_REQUIRED"

    canonical = json.dumps(
        {
            "interface": iface_key,
            "kem": kem_key,
            "sig": sig_key,
            "mtu": mtu_bytes,
            "handshake_bytes": handshake_bytes,
            "posture": posture,
        },
        sort_keys=True,
    ).encode("utf-8")
    digest = hashlib.sha256(canonical).hexdigest()

    return PqcAssessmentReport(
        interface=iface_key,
        kem_algorithm=kem_key,
        sig_algorithm=sig_key,
        nist_security_level=nist_level,
        quantum_safe=quantum_safe,
        handshake_bytes=handshake_bytes,
        mtu_bytes=mtu_bytes,
        estimated_packets=est_packets,
        crypto_cpu_ms=round(crypto_cpu_ms, 3),
        total_handshake_ms=round(total_handshake_ms, 3),
        interface_sla_ms=round(sla["max_handshake_ms"], 2),
        meets_latency_sla=meets_sla,
        hndl_risk_score=hndl_risk,
        wg11_posture=posture,
        policy_digest_sha256=digest,
    )
