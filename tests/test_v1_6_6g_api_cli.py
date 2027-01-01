"""API, OpenAPI 3.1.0, and CLI tests for 6G v1.6.0 features."""

from __future__ import annotations

import json

from openran.api import OpenRanApp
from openran.cli import main as cli_main


def test_v1_6_6g_api_endpoints_and_openapi() -> None:
    app = OpenRanApp(":memory:")
    try:
        st, _, spec = app.dispatch("GET", "/openapi.json")
        assert st == 200
        assert "/6g/cf-mimo/evaluate" in spec["paths"]
        assert "/6g/pqc/assess" in spec["paths"]

        st, _, cf = app.dispatch(
            "POST",
            "/6g/cf-mimo/evaluate",
            {"carrier_ghz": 12.0, "num_aps": 16, "num_ues": 12, "cluster_size_k": 4},
        )
        assert st == 200
        assert cf["cell_edge_gain_x"] > 1.0
        assert cf["meets_fronthaul_sla"] is True

        st, _, pqc = app.dispatch(
            "POST",
            "/6g/pqc/assess",
            {"interface": "E2", "kem_algorithm": "X25519+ML-KEM-768", "sig_algorithm": "ML-DSA-65"},
        )
        assert st == 200
        assert pqc["quantum_safe"] is True
        assert pqc["wg11_posture"] == "QUANTUM_SAFE_COMPLIANT"

        st, _, err = app.dispatch("POST", "/6g/pqc/assess", {"interface": "INVALID"})
        assert st == 400
        assert "error" in err

        st, _, err2 = app.dispatch("POST", "/6g/cf-mimo/evaluate", {"num_aps": 2, "cluster_size_k": 8})
        assert st == 400
        assert "error" in err2
    finally:
        app.close()


def test_v1_6_cli_cf_mimo_and_pqc_subcommands(capsys) -> None:
    rc = cli_main(["cf-mimo-eval", "--carrier-ghz", "12", "--aps", "16", "--ues", "12", "--cluster-k", "4"])
    assert rc == 0
    cf_out = json.loads(capsys.readouterr().out)
    assert cf_out["combining_scheme"] == "L_MMSE"
    assert cf_out["cell_edge_gain_x"] > 1.0

    rc = cli_main(["pqc-assess", "--interface", "E2", "--kem", "ML-KEM-768", "--sig", "ML-DSA-65"])
    assert rc == 0
    pqc_out = json.loads(capsys.readouterr().out)
    assert pqc_out["quantum_safe"] is True
    assert pqc_out["nist_security_level"] == 3
