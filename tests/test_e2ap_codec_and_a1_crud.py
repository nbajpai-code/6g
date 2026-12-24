"""Tests for E2AP v3.0 wire framing codec, WG11 HMAC attestation, A1 CRUD, and O2 scaling."""

from __future__ import annotations

import pytest

from openran.api import OpenRanApp
from openran.e2 import E2NodeSimulator
from openran.e2ap_codec import (
    E2apFrameError,
    build_e2_setup_pdu,
    build_ric_control_ack_pdu,
    build_ric_control_pdu,
    build_ric_indication_pdu,
    decode_e2ap_pdu,
    encode_e2ap_pdu,
)
from openran.models import E2ControlAction
from openran.sdl import SharedDataLayer


def test_e2ap_wire_codec_roundtrip_crc_and_wg11_hmac() -> None:
    sdl = SharedDataLayer(":memory:")
    try:
        sim = E2NodeSimulator(sdl, seed=2030)
        node = sdl.list_nodes()[0]
        kpm = sim.emit_kpm_indications()[0]
        action = E2ControlAction(
            control_id="RC-WIRE-01",
            xapp_name="IsacSensingXApp",
            node_id=node.node_id,
            cell_id=node.cell_id,
            action_type="CONTROL_BEAM_STEER",
            parameters={"beam_azimuth_delta_deg": 12.0},
        )

        secret = "oran-wg11-shared-test-key"
        for pdu in (
            build_e2_setup_pdu(node),
            build_ric_indication_pdu(kpm),
            build_ric_control_pdu(action),
            build_ric_control_ack_pdu("RC-WIRE-01", node.node_id, "applied"),
        ):
            wire = encode_e2ap_pdu(pdu, shared_secret=secret)
            decoded = decode_e2ap_pdu(wire, shared_secret=secret)
            assert decoded["message_type"] == pdu["message_type"]
            assert decoded["e2ap_version"] == "3.0"
            assert "wg11_hmac" in decoded

        # Corrupted wire byte triggers CRC32 mismatch
        wire_ok = encode_e2ap_pdu(build_e2_setup_pdu(node), shared_secret=secret)
        corrupted = bytearray(wire_ok)
        corrupted[12] ^= 0xFF
        with pytest.raises(E2apFrameError, match="CRC32 mismatch"):
            decode_e2ap_pdu(bytes(corrupted), shared_secret=secret)

        # Wrong WG11 shared secret fails HMAC verification
        with pytest.raises(E2apFrameError, match="HMAC-SHA256 verification failed"):
            decode_e2ap_pdu(wire_ok, shared_secret="wrong-secret")
    finally:
        sdl.close()


def test_a1_policy_crud_o2_scale_and_e2_codec_endpoints() -> None:
    app = OpenRanApp(":memory:")
    try:
        # PUT creates/updates explicit policy ID
        st, _, created = app.dispatch(
            "PUT",
            "/a1-p/policies/POL-ISAC-CUSTOM",
            {
                "policy_type_id": "ORAN_IsacSensing_6G_1.0",
                "statement": {"max_sensing_error_cm": 3.5, "beam_resteer_enabled": 1.0},
            },
        )
        assert st == 200
        assert created["policy_id"] == "POL-ISAC-CUSTOM"

        # GET by policy ID
        st, _, fetched = app.dispatch("GET", "/a1-p/policies/POL-ISAC-CUSTOM")
        assert st == 200
        assert fetched["statement"]["max_sensing_error_cm"] == 3.5

        # DELETE removes policy ID
        st, _, deleted = app.dispatch("DELETE", "/a1-p/policies/POL-ISAC-CUSTOM")
        assert st == 200
        assert deleted["deleted"] is True

        st, _, _ = app.dispatch("GET", "/a1-p/policies/POL-ISAC-CUSTOM")
        assert st == 404

        # O2 O-Cloud scale valid + over-capacity rejection
        st, _, scaled = app.dispatch(
            "POST",
            "/o2/ocloud/scale",
            {"ocloud_id": "OCLOUD-EDGE-01", "ran_allocated_gpu": 2.5, "ai_workload_gpu": 5.0},
        )
        assert st == 200
        assert scaled["ai_workload_gpu"] == 5.0

        st, _, err = app.dispatch(
            "POST",
            "/o2/ocloud/scale",
            {"ocloud_id": "OCLOUD-EDGE-01", "ran_allocated_gpu": 6.0, "ai_workload_gpu": 6.0},
        )
        assert st == 400
        assert "exceed capacity" in err["error"]

        # E2AP wire round-trip endpoint
        st, _, rt = app.dispatch(
            "POST",
            "/e2/codec/roundtrip",
            {"node_id": "E2-GNB-THZ-03", "shared_secret": "wg11-demo"},
        )
        assert st == 200
        assert rt["wire_bytes"] > 50
        assert rt["wg11_hmac_signed"] is True
        assert rt["decoded_pdu"]["procedure_code"] == 1
    finally:
        app.close()
