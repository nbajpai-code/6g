"""Unified CLI entrypoint for the 6G Open RAN (O-RAN) OSS Stack."""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from openran.__version__ import __version__


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="openran-6g",
        description="6G Open RAN (O-RAN Alliance WG1-WG11 / AI-RAN) OSS Reference Stack",
    )
    parser.add_argument("--version", action="version", version=f"openran-6g {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_serve = sub.add_parser("serve", help="Run the O-RAN Control Plane API & Glass-Box RIC Console")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8080)
    p_serve.add_argument("--db", default="openran_6g.db")

    sub.add_parser("benchmark", help="Run the deterministic 6G Open RAN RIC benchmark suite")
    sub.add_parser("ntn-sim", help="Run 3GPP Rel-20 NTN LEO satellite beam-handover simulation")
    p_comp = sub.add_parser("compliance", help="Export SHA-256 signed O-RAN WG11 compliance report")
    p_comp.add_argument("--db", default=":memory:")

    p_ris = sub.add_parser("ris-opt", help="Run 6G Reconfigurable Intelligent Surface (RIS) link & phase optimizer")
    p_ris.add_argument("--carrier-ghz", type=float, default=28.0)
    p_ris.add_argument("--elements", type=int, default=256)
    p_ris.add_argument("--phase-bits", type=int, default=2)
    p_ris.add_argument("--active-gain-db", type=float, default=0.0)

    p_sem = sub.add_parser("semantic-eval", help="Evaluate 6G AI-native semantic communication vs bit-level link")
    p_sem.add_argument("--task", default="HOLOGRAPHIC_XR")
    p_sem.add_argument("--snr-db", type=float, default=2.0)
    p_sem.add_argument("--bandwidth-mhz", type=float, default=100.0)

    p_cf = sub.add_parser("cf-mimo-eval", help="Evaluate 6G Cell-Free Massive MIMO user-centric cluster & fronthaul")
    p_cf.add_argument("--carrier-ghz", type=float, default=12.0)
    p_cf.add_argument("--aps", type=int, default=16)
    p_cf.add_argument("--ues", type=int, default=12)
    p_cf.add_argument("--cluster-k", type=int, default=4)
    p_cf.add_argument("--scheme", default="L_MMSE")

    p_pqc = sub.add_parser("pqc-assess", help="Assess 6G NIST PQC (ML-KEM/ML-DSA) readiness on O-RAN WG11 interfaces")
    p_pqc.add_argument("--interface", default="E2")
    p_pqc.add_argument("--kem", default="X25519+ML-KEM-768")
    p_pqc.add_argument("--sig", default="ML-DSA-65")
    p_pqc.add_argument("--mtu", type=int, default=1500)

    args = parser.parse_args(argv)
    if args.command == "serve":
        from openran.api import OpenRanServer

        srv = OpenRanServer((args.host, args.port), db_path=args.db)
        print(f"openran-6g v{__version__} listening on http://{args.host}:{args.port}/")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.server_close()
        return 0

    if args.command == "benchmark":
        from benchmarks.run_ric_benchmark import run_benchmark

        print(json.dumps(run_benchmark(), indent=2))
        return 0

    if args.command == "ntn-sim":
        from openran.ntn_xapp import NtnBeamHandoverXApp, sample_ntn_pass

        xapp = NtnBeamHandoverXApp()
        actions, alarms, telemetry = xapp.evaluate_ntn_links(sample_ntn_pass())
        print(
            json.dumps(
                {
                    "xapp": xapp.name,
                    "actions": [a.to_dict() for a in actions],
                    "alarms": [al.to_dict() for al in alarms],
                    "telemetry": telemetry,
                },
                indent=2,
            )
        )
        return 0

    if args.command == "compliance":
        from openran.e2 import E2NodeSimulator
        from openran.sdl import SharedDataLayer
        from openran.smo import SmoNonRtRic
        from openran.wg11_audit import generate_wg11_compliance_report

        sdl = SharedDataLayer(args.db)
        try:
            E2NodeSimulator(sdl)
            smo = SmoNonRtRic(sdl)
            print(json.dumps(generate_wg11_compliance_report(sdl, smo), indent=2))
        finally:
            sdl.close()
        return 0

    if args.command == "ris-opt":
        from openran.ris_controller import evaluate_ris_link, synthesize_phase_profile

        link = evaluate_ris_link(
            carrier_ghz=args.carrier_ghz,
            num_elements=args.elements,
            phase_bits=args.phase_bits,
            active_gain_db=args.active_gain_db,
        )
        profile = synthesize_phase_profile(
            num_elements=args.elements,
            incident_angle_deg=-20.0,
            target_angle_deg=35.0,
            phase_bits=args.phase_bits,
        )
        print(json.dumps({"link_report": link.to_dict(), "phase_profile": profile.to_dict()}, indent=2))
        return 0

    if args.command == "semantic-eval":
        from openran.semantic_comm import evaluate_semantic_link

        report = evaluate_semantic_link(
            task_type=args.task,
            snr_db=args.snr_db,
            bandwidth_mhz=args.bandwidth_mhz,
        )
        print(json.dumps(report.to_dict(), indent=2))
        return 0

    if args.command == "cf-mimo-eval":
        from openran.cell_free_mimo import evaluate_cell_free_mimo

        report = evaluate_cell_free_mimo(
            carrier_ghz=args.carrier_ghz,
            num_aps=args.aps,
            num_ues=args.ues,
            cluster_size_k=args.cluster_k,
            combining_scheme=args.scheme,
        )
        print(json.dumps(report.to_dict(), indent=2))
        return 0

    if args.command == "pqc-assess":
        from openran.pqc_wg11 import assess_pqc_wg11

        report = assess_pqc_wg11(
            interface=args.interface,
            kem_algorithm=args.kem,
            sig_algorithm=args.sig,
            mtu_bytes=args.mtu,
        )
        print(json.dumps(report.to_dict(), indent=2))
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
