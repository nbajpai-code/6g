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

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
