from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from openran.api import OpenRanApp

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_v1_2_openapi_wg11_compliance_ntn_api_and_cli():
    app = OpenRanApp(db_path=":memory:")
    try:
        st_oa, _, spec = app.dispatch("GET", "/openapi.json")
        assert st_oa == 200
        assert spec["openapi"] == "3.1.0"

        st_wg, _, comp = app.dispatch("GET", "/wg11/compliance")
        assert st_wg == 200
        assert comp["overall_compliant"] is True
        assert len(comp["attestation_sha256"]) == 64

        st_ntn, _, ntn = app.dispatch("POST", "/ntn/evaluate", {})
        assert st_ntn == 200
        assert ntn["links_evaluated"] == 2
        assert len(ntn["actions"]) >= 2
    finally:
        app.close()

    ntn_cli = subprocess.run(
        [sys.executable, "-m", "openran.cli", "ntn-sim"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert len(json.loads(ntn_cli.stdout)["actions"]) >= 2

    comp_cli = subprocess.run(
        [sys.executable, "-m", "openran.cli", "compliance"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(comp_cli.stdout)["overall_compliant"] is True
