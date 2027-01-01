"""Unit tests for 6G Post-Quantum Cryptography (PQC) O-RAN WG11 analyzer."""

from __future__ import annotations

import pytest

from openran.pqc_wg11 import assess_pqc_wg11


def test_pqc_hybrid_e2_is_quantum_safe_and_meets_sla() -> None:
    report = assess_pqc_wg11(
        interface="E2",
        kem_algorithm="X25519+ML-KEM-768",
        sig_algorithm="ML-DSA-65",
    )
    assert report.quantum_safe is True
    assert report.nist_security_level == 3
    assert report.meets_latency_sla is True
    assert report.wg11_posture == "QUANTUM_SAFE_COMPLIANT"
    assert report.hndl_risk_score < 0.15
    assert len(report.policy_digest_sha256) == 64


def test_classical_crypto_flags_transition_and_high_hndl_risk() -> None:
    report = assess_pqc_wg11(
        interface="A1",
        kem_algorithm="X25519_CLASSICAL",
        sig_algorithm="ECDSA-P256",
    )
    assert report.quantum_safe is False
    assert report.nist_security_level == 0
    assert report.hndl_risk_score >= 0.90
    assert report.wg11_posture == "HYBRID_TRANSITION_REQUIRED"


def test_strict_fronthaul_sla_can_exceed_budget() -> None:
    report = assess_pqc_wg11(
        interface="OPEN_FRONTHAUL_M_PLANE",
        kem_algorithm="ML-KEM-1024",
        sig_algorithm="ML-DSA-87",
        cert_chain_depth=5,
        rtt_override_ms=2.0,
    )
    assert report.meets_latency_sla is False
    assert report.wg11_posture == "SLA_BUDGET_EXCEEDED"


def test_pqc_validation_errors() -> None:
    with pytest.raises(ValueError):
        assess_pqc_wg11(interface="UNKNOWN")
    with pytest.raises(ValueError):
        assess_pqc_wg11(kem_algorithm="RSA-2048")
    with pytest.raises(ValueError):
        assess_pqc_wg11(sig_algorithm="SHA1")
    with pytest.raises(ValueError):
        assess_pqc_wg11(mtu_bytes=200)
