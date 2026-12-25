"""Tests for 6g v1.3 O-RAN Non-RT RIC rApp policy conflict detector."""

from __future__ import annotations

from openran.rapp_conflict import RappIntent, resolve_rapp_conflicts


def test_direct_and_indirect_rapp_conflicts_resolved_by_priority() -> None:
    intents = [
        RappIntent("energy-saver-rapp", priority=50, target_cell_id="cell-01", parameter="cell_sleep", desired_value="ON"),
        RappIntent("qos-assurance-rapp", priority=90, target_cell_id="cell-01", parameter="tx_power_dbm", desired_value="43"),
        RappIntent("mlb-rapp-a", priority=60, target_cell_id="cell-02", parameter="ho_offset_db", desired_value="+3"),
        RappIntent("mlb-rapp-b", priority=80, target_cell_id="cell-02", parameter="ho_offset_db", desired_value="-2"),
    ]
    report = resolve_rapp_conflicts(intents)
    assert report["conflict_count"] == 2
    assert report["approved_intents"] == 2
    types = {c["conflict_type"] for c in report["conflicts"]}
    assert types == {"DIRECT", "INDIRECT"}
    winners = {c["winner_rapp"] for c in report["conflicts"]}
    assert winners == {"qos-assurance-rapp", "mlb-rapp-b"}
    assert len(report["attestation_sha256"]) == 64
