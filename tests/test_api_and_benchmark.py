from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys

from benchmarks.run_ric_benchmark import run_benchmark
from openran.__version__ import __version__
from openran.api import OpenRanApp

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_openran_rest_api_endpoints_and_prometheus_metrics():
    app = OpenRanApp(db_path=":memory:", seed=99)
    try:
        st_h, _, health = app.dispatch("GET", "/health")
        assert st_h == 200
        assert health["version"] == __version__

        st_ui, ctype_ui, html = app.dispatch("GET", "/")
        assert st_ui == 200 and "text/html" in ctype_ui and "Glass-Box RIC Console" in html

        # Push custom A1 policy
        st_a1, _, pol = app.dispatch(
            "POST",
            "/a1-p/policies",
            {
                "policy_type_id": "ORAN_TrafficSteering_2.0",
                "statement": {"prb_high_threshold_pct": 75.0, "target_band_preference": "FR3"},
            },
        )
        assert st_a1 == 201 and pol["policy_type_id"] == "ORAN_TrafficSteering_2.0"

        # Trigger traffic surge and run full RIC control tick
        app.dispatch("POST", "/e2/scenario", {"scenario": "traffic_surge"})
        st_t, _, tick = app.dispatch("POST", "/ric/loop/tick", {})
        assert st_t == 200
        assert len(tick["near_rt_ric"]["applied_controls"]) >= 1
        assert tick["non_rt_ric"]["ai_ran_gpu_scheduler_rapp"]["total_ai_inference_gpu_units"] > 0

        # Prometheus metrics & SHA-256 audit check
        st_m, ctype_m, prom = app.dispatch("GET", "/metrics")
        assert st_m == 200 and "text/plain" in ctype_m
        assert "openran_build_info" in prom

        st_aud, _, audit = app.dispatch("GET", "/ric/audit")
        assert st_aud == 200 and audit["integrity_verified"] is True
    finally:
        app.close()


def test_ric_benchmark_and_packaging_metadata():
    res = run_benchmark()
    assert res["congestion_relief_prb_pct"] > 10.0
    assert res["hrllc_latency_after_ms"] < res["hrllc_latency_before_ms"]
    assert res["energy_savings_pct"] >= 20.0
    assert res["wg11_jamming_quarantined"] is True
    assert res["audit_integrity_verified"] is True

    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, flags=re.MULTILINE)
    assert m is not None and m.group(1) == __version__
    assert f"## [{__version__}]" in (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, "-m", "openran.cli", "--version"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert __version__ in proc.stdout
