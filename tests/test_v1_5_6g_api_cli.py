"""API, OpenAPI 3.1.0, and CLI tests for 6G v1.5.0 features."""

from __future__ import annotations

import json

from openran.api import OpenRanApp
from openran.cli import main as cli_main


def test_v1_5_6g_api_endpoints_and_openapi() -> None:
    app = OpenRanApp(":memory:")
    try:
        st, _, spec = app.dispatch("GET", "/openapi.json")
        assert st == 200
        for route in (
            "/6g/ris/optimize",
            "/6g/semantic/evaluate",
            "/6g/thz/link-budget",
            "/6g/energy/optimize",
            "/6g/isac/analyze",
        ):
            assert route in spec["paths"]

        st, _, ris = app.dispatch(
            "POST",
            "/6g/ris/optimize",
            {"carrier_ghz": 28.0, "num_elements": 512, "phase_bits": 2, "active_gain_db": 10.0},
        )
        assert st == 200
        assert ris["link_report"]["recommended_action"] == "ACTIVATE_RIS_REFLECTION"
        assert ris["phase_profile"]["num_states"] == 4

        st, _, sem = app.dispatch(
            "POST",
            "/6g/semantic/evaluate",
            {"task_type": "DIGITAL_TWIN_TELEMETRY", "snr_db": 1.5, "bandwidth_mhz": 100.0},
        )
        assert st == 200
        assert sem["cliff_advantage_pct"] > 50.0

        st, _, thz = app.dispatch("POST", "/6g/thz/link-budget", {"freq_ghz": 140.0, "distance_m": 100.0})
        assert st == 200
        assert thz["shannon_capacity_gbps"] > 0

        st, _, energy = app.dispatch(
            "POST",
            "/6g/energy/optimize",
            {"cell_id": "CELL-01", "hourly_prb_loads": [0.02, 0.08, 0.60, 0.05]},
        )
        assert st == 200
        assert energy["savings_percent"] > 0

        st, _, isac = app.dispatch("POST", "/6g/isac/analyze", {"carrier_ghz": 140.0, "bandwidth_mhz": 2000.0})
        assert st == 200
        assert isac["range_resolution_m"] < 0.1

        st, _, err = app.dispatch("POST", "/6g/semantic/evaluate", {"task_type": "INVALID"})
        assert st == 400
        assert "error" in err
    finally:
        app.close()


def test_v1_5_cli_ris_and_semantic_subcommands(capsys) -> None:
    rc = cli_main(["ris-opt", "--carrier-ghz", "28", "--elements", "256", "--active-gain-db", "12"])
    assert rc == 0
    ris_out = json.loads(capsys.readouterr().out)
    assert ris_out["link_report"]["active_ris"] is True

    rc = cli_main(["semantic-eval", "--task", "AUTONOMOUS_V2X", "--snr-db", "1.0"])
    assert rc == 0
    sem_out = json.loads(capsys.readouterr().out)
    assert sem_out["task_type"] == "AUTONOMOUS_V2X"
    assert sem_out["bandwidth_savings_pct"] == 90.0
