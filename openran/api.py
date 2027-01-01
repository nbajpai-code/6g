"""
Zero-Dependency O-RAN Control Plane REST API & Glass-Box RIC Console.

Implements standards-aligned endpoints for:
- A1 Policy Management: GET /a1-p/policytypes, GET/POST /a1-p/policies
- E2 Interface:         GET /e2/nodes, GET /e2/indications, POST /e2/scenario
- O1 FCAPS:             GET /o1/kpm, GET /o1/alarms
- O2 O-Cloud (AI-RAN):  GET /o2/ocloud
- Near-RT/Non-RT RIC:   GET /ric/xapps, GET /ric/controls, GET /ric/conflicts,
                        POST /ric/loop/tick, GET /ric/audit
- Observability:        GET /health, GET /metrics (Prometheus 0.0.4), GET /
"""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from openran.__version__ import __version__
from openran.cell_free_mimo import evaluate_cell_free_mimo
from openran.e2 import E2NodeSimulator
from openran.e2ap_codec import (
    E2apFrameError,
    build_e2_setup_pdu,
    decode_e2ap_pdu,
    encode_e2ap_pdu,
)
from openran.energy_saver import optimize_cell_energy
from openran.isac_radar import analyze_isac_link
from openran.near_rt_ric import NearRtRic
from openran.ntn_xapp import NtnBeamHandoverXApp, NtnSatelliteLink, sample_ntn_pass
from openran.openapi import build_oran_openapi_spec
from openran.pqc_wg11 import assess_pqc_wg11
from openran.ris_controller import evaluate_ris_link, synthesize_phase_profile
from openran.sdl import SharedDataLayer
from openran.semantic_comm import evaluate_semantic_link
from openran.smo import SmoNonRtRic
from openran.thz_channel import evaluate_thz_link_budget
from openran.wg11_audit import generate_wg11_compliance_report

CONSOLE_HTML_PATH = Path(__file__).resolve().parent / "console.html"


class OpenRanApp:
    """Transport-agnostic router backing the O-RAN HTTP server and in-process tests."""

    def __init__(self, db_path: str | Path = "openran_6g.db", *, seed: int = 2030) -> None:
        self.sdl = SharedDataLayer(db_path)
        self.e2_sim = E2NodeSimulator(self.sdl, seed=seed)
        self.ric = NearRtRic(self.sdl, self.e2_sim)
        self.smo = SmoNonRtRic(self.sdl)

    def close(self) -> None:
        self.sdl.close()

    def _prometheus_metrics(self) -> str:
        o1 = self.smo.get_o1_kpm_summary()
        o2 = self.smo.get_o2_ocloud_status()
        alarms = self.sdl.list_alarms(active_only=True)
        lines = [
            "# HELP openran_build_info Build version info for 6G Open RAN stack.",
            "# TYPE openran_build_info gauge",
            f'openran_build_info{{version="{__version__}"}} 1',
            "# HELP openran_e2_nodes_active Active disaggregated E2 nodes.",
            "# TYPE openran_e2_nodes_active gauge",
            f"openran_e2_nodes_active {o1.get('nodes_active', 0)}",
            "# HELP openran_e2_nodes_sleep Deep-sleep E2 nodes.",
            "# TYPE openran_e2_nodes_sleep gauge",
            f"openran_e2_nodes_sleep {o1.get('nodes_sleep', 0)}",
            "# HELP openran_ran_power_watts Instantaneous aggregate RAN transmit power (W).",
            "# TYPE openran_ran_power_watts gauge",
            f"openran_ran_power_watts {o1.get('instant_ran_power_watts', 0.0)}",
            "# HELP openran_hrllc_latency_ms Average 6G HRLLC latency (ms).",
            "# TYPE openran_hrllc_latency_ms gauge",
            f"openran_hrllc_latency_ms {o1.get('avg_hrllc_latency_ms', 0.0)}",
            "# HELP openran_ocloud_ai_gpu_units O-Cloud GPU units allocated to AI inference (AI-RAN).",
            "# TYPE openran_ocloud_ai_gpu_units gauge",
            f"openran_ocloud_ai_gpu_units {o2.get('ai_workload_gpu', 0.0)}",
            "# HELP openran_o1_active_alarms Active O1 FM alarms.",
            "# TYPE openran_o1_active_alarms gauge",
            f"openran_o1_active_alarms {len(alarms)}",
        ]
        return "\n".join(lines) + "\n"

    def dispatch(
        self, method: str, raw_path: str, body: Optional[Dict[str, Any]] = None
    ) -> Tuple[int, str, Any]:
        parsed = urlparse(raw_path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        upper = method.upper()
        payload = body if isinstance(body, dict) else {}

        if upper == "GET":
            if path == "/":
                html = (
                    CONSOLE_HTML_PATH.read_text(encoding="utf-8")
                    if CONSOLE_HTML_PATH.exists()
                    else "<h1>6G Open RAN RIC Console</h1>"
                )
                return int(HTTPStatus.OK), "text/html; charset=utf-8", html

            if path == "/health":
                return (
                    int(HTTPStatus.OK),
                    "application/json; charset=utf-8",
                    {
                        "status": "ok",
                        "service": "openran-6g",
                        "version": __version__,
                        "scenario": self.e2_sim.active_scenario,
                    },
                )

            if path == "/metrics":
                return (
                    int(HTTPStatus.OK),
                    "text/plain; version=0.0.4; charset=utf-8",
                    self._prometheus_metrics(),
                )

            if path == "/openapi.json":
                return (
                    int(HTTPStatus.OK),
                    "application/json; charset=utf-8",
                    build_oran_openapi_spec(),
                )

            if path == "/wg11/compliance":
                return (
                    int(HTTPStatus.OK),
                    "application/json; charset=utf-8",
                    generate_wg11_compliance_report(self.sdl, self.smo),
                )

            if path == "/a1-p/policytypes":
                return int(HTTPStatus.OK), "application/json; charset=utf-8", {"policy_types": self.smo.list_policy_types()}

            if path == "/a1-p/policies":
                ptype = (query.get("policy_type_id") or [None])[0]
                return int(HTTPStatus.OK), "application/json; charset=utf-8", {"policies": self.smo.list_a1_policies(policy_type_id=ptype)}

            if path.startswith("/a1-p/policies/"):
                pid = path.split("/a1-p/policies/", 1)[1].strip("/")
                pol = self.smo.get_a1_policy(pid)
                if pol is None:
                    return int(HTTPStatus.NOT_FOUND), "application/json; charset=utf-8", {"error": f"A1 policy '{pid}' not found."}
                return int(HTTPStatus.OK), "application/json; charset=utf-8", pol

            if path == "/e2/nodes":
                return int(HTTPStatus.OK), "application/json; charset=utf-8", {"scenario": self.e2_sim.active_scenario, "nodes": [n.to_dict() for n in self.sdl.list_nodes()]}

            if path == "/e2/indications":
                node_id = (query.get("node_id") or [None])[0]
                limit = int((query.get("limit") or ["30"])[0])
                return int(HTTPStatus.OK), "application/json; charset=utf-8", {"indications": self.sdl.list_kpm(node_id=node_id, limit=limit)}

            if path == "/o1/kpm":
                return int(HTTPStatus.OK), "application/json; charset=utf-8", self.smo.get_o1_kpm_summary()

            if path == "/o1/alarms":
                return int(HTTPStatus.OK), "application/json; charset=utf-8", {"alarms": self.sdl.list_alarms()}

            if path == "/o2/ocloud":
                return int(HTTPStatus.OK), "application/json; charset=utf-8", self.smo.get_o2_ocloud_status()

            if path == "/ric/xapps":
                return int(HTTPStatus.OK), "application/json; charset=utf-8", {"xapps": self.ric.list_xapps()}

            if path == "/ric/controls":
                return int(HTTPStatus.OK), "application/json; charset=utf-8", {"controls": self.sdl.list_controls(limit=50)}

            if path == "/ric/conflicts":
                return int(HTTPStatus.OK), "application/json; charset=utf-8", {"conflicts": self.ric.conflict_history[-50:]}

            if path == "/ric/audit":
                return int(HTTPStatus.OK), "application/json; charset=utf-8", self.sdl.verify_control_audit_integrity()

            return int(HTTPStatus.NOT_FOUND), "application/json; charset=utf-8", {"error": f"Route '{path}' not found."}

        if upper == "POST":
            if path == "/a1-p/policies":
                ptype = str(payload.get("policy_type_id") or "")
                stmt = payload.get("statement")
                if not isinstance(stmt, dict):
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": "Field 'statement' (object) is required."}
                try:
                    pol = self.smo.put_a1_policy(
                        ptype,
                        stmt,
                        scope=payload.get("scope"),
                        policy_id=payload.get("policy_id"),
                    )
                except ValueError as exc:
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": str(exc)}
                return int(HTTPStatus.CREATED), "application/json; charset=utf-8", pol.to_dict()

            if path == "/e2/scenario":
                scenario = str(payload.get("scenario") or "normal")
                try:
                    active = self.e2_sim.set_scenario(scenario)
                except ValueError as exc:
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": str(exc)}
                return int(HTTPStatus.OK), "application/json; charset=utf-8", {"scenario": active}

            if path == "/ric/loop/tick":
                near_rt = self.ric.run_control_tick()
                non_rt = self.smo.run_rapps()
                return (
                    int(HTTPStatus.OK),
                    "application/json; charset=utf-8",
                    {"scenario": self.e2_sim.active_scenario, "near_rt_ric": near_rt, "non_rt_ric": non_rt},
                )

            if path == "/o2/ocloud/scale":
                ocloud_id = str(payload.get("ocloud_id") or "")
                try:
                    ran_gpu = float(payload["ran_allocated_gpu"])
                    ai_gpu = float(payload["ai_workload_gpu"])
                    updated = self.smo.scale_o2_ocloud(
                        ocloud_id, ran_allocated_gpu=ran_gpu, ai_workload_gpu=ai_gpu
                    )
                except (KeyError, TypeError, ValueError) as exc:
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": str(exc)}
                return int(HTTPStatus.OK), "application/json; charset=utf-8", updated

            if path == "/e2/codec/roundtrip":
                node_id = str(payload.get("node_id") or "E2-GNB-THZ-03")
                node = self.sdl.get_node(node_id)
                if node is None:
                    return int(HTTPStatus.NOT_FOUND), "application/json; charset=utf-8", {"error": f"E2 node '{node_id}' not found."}
                secret = payload.get("shared_secret")
                secret_str = str(secret) if secret is not None else None
                try:
                    pdu = build_e2_setup_pdu(node)
                    wire = encode_e2ap_pdu(pdu, shared_secret=secret_str)
                    decoded = decode_e2ap_pdu(wire, shared_secret=secret_str)
                except E2apFrameError as exc:
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": str(exc)}
                return (
                    int(HTTPStatus.OK),
                    "application/json; charset=utf-8",
                    {
                        "wire_bytes": len(wire),
                        "wg11_hmac_signed": secret_str is not None,
                        "decoded_pdu": decoded,
                    },
                )

            if path == "/ntn/evaluate":
                raw_links = payload.get("links")
                if raw_links is None:
                    links = sample_ntn_pass()
                elif isinstance(raw_links, list) and raw_links:
                    try:
                        links = [NtnSatelliteLink(**item) for item in raw_links]
                    except TypeError as exc:
                        return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": str(exc)}
                else:
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": "Field 'links' must be a non-empty list."}
                xapp = NtnBeamHandoverXApp()
                actions, alarms, telemetry = xapp.evaluate_ntn_links(links)
                return (
                    int(HTTPStatus.OK),
                    "application/json; charset=utf-8",
                    {
                        "xapp": xapp.name,
                        "links_evaluated": len(telemetry),
                        "actions": [a.to_dict() for a in actions],
                        "alarms": [al.to_dict() for al in alarms],
                        "telemetry": telemetry,
                    },
                )

            if path == "/6g/ris/optimize":
                try:
                    carrier_ghz = float(payload.get("carrier_ghz", 28.0))
                    num_elements = int(payload.get("num_elements", 256))
                    phase_bits = int(payload.get("phase_bits", 2))
                    link = evaluate_ris_link(
                        carrier_ghz=carrier_ghz,
                        num_elements=num_elements,
                        tx_ris_dist_m=float(payload.get("tx_ris_dist_m", 40.0)),
                        ris_rx_dist_m=float(payload.get("ris_rx_dist_m", 25.0)),
                        tx_power_dbm=float(payload.get("tx_power_dbm", 30.0)),
                        bandwidth_mhz=float(payload.get("bandwidth_mhz", 400.0)),
                        phase_bits=phase_bits,
                        active_gain_db=float(payload.get("active_gain_db", 0.0)),
                        direct_path_blocked_db=float(payload.get("direct_path_blocked_db", 35.0)),
                    )
                    profile = synthesize_phase_profile(
                        num_elements=num_elements,
                        incident_angle_deg=float(payload.get("incident_angle_deg", -20.0)),
                        target_angle_deg=float(payload.get("target_angle_deg", 35.0)),
                        phase_bits=phase_bits,
                    )
                except (TypeError, ValueError) as exc:
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": str(exc)}
                return (
                    int(HTTPStatus.OK),
                    "application/json; charset=utf-8",
                    {"link_report": link.to_dict(), "phase_profile": profile.to_dict()},
                )

            if path == "/6g/semantic/evaluate":
                try:
                    report = evaluate_semantic_link(
                        task_type=str(payload.get("task_type") or "HOLOGRAPHIC_XR"),
                        snr_db=float(payload.get("snr_db", 2.0)),
                        bandwidth_mhz=float(payload.get("bandwidth_mhz", 100.0)),
                        max_latency_ms=float(payload.get("max_latency_ms", 5.0)),
                        semantic_fidelity_target=float(payload.get("semantic_fidelity_target", 0.90)),
                    )
                except (TypeError, ValueError) as exc:
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": str(exc)}
                return int(HTTPStatus.OK), "application/json; charset=utf-8", report.to_dict()

            if path == "/6g/thz/link-budget":
                try:
                    report = evaluate_thz_link_budget(
                        freq_ghz=float(payload.get("freq_ghz", 140.0)),
                        distance_m=float(payload.get("distance_m", 120.0)),
                        bandwidth_ghz=float(payload.get("bandwidth_ghz", 4.0)),
                        tx_power_dbm=float(payload.get("tx_power_dbm", 20.0)),
                        tx_antenna_elements=int(payload.get("tx_antenna_elements", 256)),
                        rx_antenna_elements=int(payload.get("rx_antenna_elements", 64)),
                        humidity_pct=float(payload.get("humidity_pct", 50.0)),
                    )
                except (TypeError, ValueError) as exc:
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": str(exc)}
                return int(HTTPStatus.OK), "application/json; charset=utf-8", report

            if path == "/6g/energy/optimize":
                loads = payload.get("hourly_prb_loads")
                if loads is None:
                    loads = [0.02, 0.05, 0.15, 0.45, 0.75, 0.08]
                if not isinstance(loads, list):
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": "Field 'hourly_prb_loads' must be a list."}
                try:
                    plan = optimize_cell_energy(
                        cell_id=str(payload.get("cell_id") or "CELL-6G-FR3-01"),
                        hourly_prb_loads=[float(x) for x in loads],
                        peak_power_kw=float(payload.get("peak_power_kw", 1.8)),
                        max_wakeup_ms=float(payload.get("max_wakeup_ms", 10.0)),
                        grid_kg_co2_per_kwh=float(payload.get("grid_kg_co2_per_kwh", 0.38)),
                    )
                except (TypeError, ValueError) as exc:
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": str(exc)}
                return int(HTTPStatus.OK), "application/json; charset=utf-8", plan.to_dict()

            if path == "/6g/isac/analyze":
                try:
                    report = analyze_isac_link(
                        carrier_ghz=float(payload.get("carrier_ghz", 140.0)),
                        bandwidth_mhz=float(payload.get("bandwidth_mhz", 2000.0)),
                        cpi_ms=float(payload.get("cpi_ms", 10.0)),
                        snr_db=float(payload.get("snr_db", 15.0)),
                        sensing_duty_ratio=float(payload.get("sensing_duty_ratio", 0.25)),
                    )
                except (TypeError, ValueError) as exc:
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": str(exc)}
                return int(HTTPStatus.OK), "application/json; charset=utf-8", report.to_dict()

            if path == "/6g/cf-mimo/evaluate":
                try:
                    report = evaluate_cell_free_mimo(
                        carrier_ghz=float(payload.get("carrier_ghz", 12.0)),
                        bandwidth_mhz=float(payload.get("bandwidth_mhz", 200.0)),
                        num_aps=int(payload.get("num_aps", 16)),
                        antennas_per_ap=int(payload.get("antennas_per_ap", 4)),
                        num_ues=int(payload.get("num_ues", 12)),
                        cluster_size_k=int(payload.get("cluster_size_k", 4)),
                        combining_scheme=str(payload.get("combining_scheme") or "L_MMSE"),
                        pilot_length=int(payload.get("pilot_length", 16)),
                        fronthaul_cap_gbps_per_ap=float(payload.get("fronthaul_cap_gbps_per_ap", 25.0)),
                    )
                except (TypeError, ValueError) as exc:
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": str(exc)}
                return int(HTTPStatus.OK), "application/json; charset=utf-8", report.to_dict()

            if path == "/6g/pqc/assess":
                try:
                    rtt_raw = payload.get("rtt_override_ms")
                    report = assess_pqc_wg11(
                        interface=str(payload.get("interface") or "E2"),
                        kem_algorithm=str(payload.get("kem_algorithm") or "X25519+ML-KEM-768"),
                        sig_algorithm=str(payload.get("sig_algorithm") or "ML-DSA-65"),
                        mtu_bytes=int(payload.get("mtu_bytes", 1500)),
                        cert_chain_depth=int(payload.get("cert_chain_depth", 2)),
                        rtt_override_ms=None if rtt_raw is None else float(rtt_raw),
                    )
                except (TypeError, ValueError) as exc:
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": str(exc)}
                return int(HTTPStatus.OK), "application/json; charset=utf-8", report.to_dict()

            return int(HTTPStatus.NOT_FOUND), "application/json; charset=utf-8", {"error": f"Route '{path}' not found."}

        if upper == "PUT":
            if path.startswith("/a1-p/policies/"):
                pid = path.split("/a1-p/policies/", 1)[1].strip("/")
                ptype = str(payload.get("policy_type_id") or "")
                stmt = payload.get("statement")
                if not isinstance(stmt, dict):
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": "Field 'statement' (object) is required."}
                try:
                    pol = self.smo.put_a1_policy(
                        ptype,
                        stmt,
                        scope=payload.get("scope"),
                        policy_id=pid,
                    )
                except ValueError as exc:
                    return int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": str(exc)}
                return int(HTTPStatus.OK), "application/json; charset=utf-8", pol.to_dict()
            return int(HTTPStatus.NOT_FOUND), "application/json; charset=utf-8", {"error": f"Route '{path}' not found."}

        if upper == "DELETE":
            if path.startswith("/a1-p/policies/"):
                pid = path.split("/a1-p/policies/", 1)[1].strip("/")
                deleted = self.smo.delete_a1_policy(pid)
                if not deleted:
                    return int(HTTPStatus.NOT_FOUND), "application/json; charset=utf-8", {"error": f"A1 policy '{pid}' not found."}
                return int(HTTPStatus.OK), "application/json; charset=utf-8", {"deleted": True, "policy_id": pid}
            return int(HTTPStatus.NOT_FOUND), "application/json; charset=utf-8", {"error": f"Route '{path}' not found."}

        return int(HTTPStatus.METHOD_NOT_ALLOWED), "application/json; charset=utf-8", {"error": f"Method '{upper}' not allowed."}


class OpenRanServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address: Tuple[str, int], *, db_path: str | Path = "openran_6g.db") -> None:
        self.app = OpenRanApp(db_path=db_path)
        super().__init__(server_address, OpenRanHandler)

    def server_close(self) -> None:
        try:
            self.app.close()
        finally:
            super().server_close()


class OpenRanHandler(BaseHTTPRequestHandler):
    server: OpenRanServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send(self, status: int, ctype: str, payload: Any) -> None:
        raw = (
            payload.encode("utf-8")
            if isinstance(payload, str)
            else json.dumps(payload, indent=2).encode("utf-8")
        )
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        st, ctype, payload = self.server.app.dispatch("GET", self.path)
        self._send(st, ctype, payload)

    def _read_json_body(self) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}, None
        try:
            return json.loads(self.rfile.read(length).decode("utf-8")), None
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            return None, str(exc)

    def do_POST(self) -> None:  # noqa: N802
        body, err = self._read_json_body()
        if err is not None:
            self._send(int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": err})
            return
        st, ctype, payload = self.server.app.dispatch("POST", self.path, body)
        self._send(st, ctype, payload)

    def do_PUT(self) -> None:  # noqa: N802
        body, err = self._read_json_body()
        if err is not None:
            self._send(int(HTTPStatus.BAD_REQUEST), "application/json; charset=utf-8", {"error": err})
            return
        st, ctype, payload = self.server.app.dispatch("PUT", self.path, body)
        self._send(st, ctype, payload)

    def do_DELETE(self) -> None:  # noqa: N802
        st, ctype, payload = self.server.app.dispatch("DELETE", self.path)
        self._send(st, ctype, payload)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 6G Open RAN RIC Control Plane & Console.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--db", default="openran_6g.db")
    args = parser.parse_args()
    srv = OpenRanServer((args.host, args.port), db_path=args.db)
    print(f"6G Open RAN RIC Console listening on http://{args.host}:{args.port}/")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
