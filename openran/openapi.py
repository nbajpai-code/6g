"""OpenAPI 3.1.0 specification builder for the 6G Open RAN Control Plane API (v1.2.0)."""

from __future__ import annotations

from typing import Any, Dict

from openran.__version__ import __version__


def build_oran_openapi_spec(version: str = __version__) -> Dict[str, Any]:
    """Return an OpenAPI 3.1.0 machine-readable schema for O-RAN A1/E2/O1/O2/RIC/NTN routes."""
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "6G Open RAN (O-RAN Alliance WG1-WG11 / AI-RAN) Control Plane API",
            "version": version,
            "description": (
                "Standards-aligned REST control plane for O-RAN A1 Policy Management, "
                "E2AP v3.0 wire framing & telemetry, O1 FCAPS, O2 O-Cloud AI-RAN GPU "
                "scaling, 3GPP Rel-20 NTN LEO beam handover, and WG11 zero-trust audits."
            ),
            "license": {"name": "MIT", "url": "https://opensource.org/licenses/MIT"},
        },
        "paths": {
            "/health": {"get": {"summary": "Liveness & active E2 scenario status", "responses": {"200": {"description": "OK"}}}},
            "/metrics": {"get": {"summary": "Prometheus 0.0.4 RAN & AI-RAN GPU metrics", "responses": {"200": {"description": "Prometheus exposition"}}}},
            "/openapi.json": {"get": {"summary": "OpenAPI 3.1.0 machine-readable schema", "responses": {"200": {"description": "OpenAPI JSON"}}}},
            "/a1-p/policytypes": {"get": {"summary": "List registered O-RAN A1 policy types", "responses": {"200": {"description": "Policy types"}}}},
            "/a1-p/policies": {
                "get": {"summary": "List enforced O-RAN A1 policies", "responses": {"200": {"description": "A1 policies"}}},
                "post": {"summary": "Create or enforce an O-RAN A1 policy", "responses": {"201": {"description": "Created A1 policy"}}},
            },
            "/a1-p/policies/{policy_id}": {
                "get": {"summary": "Fetch a single A1 policy by ID", "responses": {"200": {"description": "A1 policy"}, "404": {"description": "Not found"}}},
                "put": {"summary": "Update an existing A1 policy by ID", "responses": {"200": {"description": "Updated A1 policy"}}},
                "delete": {"summary": "Delete an A1 policy by ID", "responses": {"200": {"description": "Deleted"}}},
            },
            "/e2/nodes": {"get": {"summary": "List disaggregated E2 gNB/CU/DU nodes", "responses": {"200": {"description": "E2 nodes"}}}},
            "/e2/indications": {"get": {"summary": "Query recent E2SM-KPM v3.0 indications", "responses": {"200": {"description": "KPM telemetry"}}}},
            "/e2/scenario": {"post": {"summary": "Switch E2 simulator traffic/fault scenario", "responses": {"200": {"description": "Scenario updated"}}}},
            "/e2/codec/roundtrip": {"post": {"summary": "Encode/decode an E2AP v3.0 wire frame with optional WG11 HMAC", "responses": {"200": {"description": "Decoded E2AP PDU"}}}},
            "/o1/kpm": {"get": {"summary": "Aggregate O1 PM/KPM KPI summary", "responses": {"200": {"description": "O1 KPM summary"}}}},
            "/o1/alarms": {"get": {"summary": "List O1 FM active and historical alarms", "responses": {"200": {"description": "O1 alarms"}}}},
            "/o2/ocloud": {"get": {"summary": "Inspect O2 O-Cloud AI-RAN GPU allocations", "responses": {"200": {"description": "O2 status"}}}},
            "/o2/ocloud/scale": {"post": {"summary": "Scale O-Cloud RAN vs AI inference GPU pools", "responses": {"200": {"description": "Scaled O-Cloud pool"}}}},
            "/ric/xapps": {"get": {"summary": "List loaded Near-RT RIC xApps and priorities", "responses": {"200": {"description": "xApps"}}}},
            "/ric/controls": {"get": {"summary": "List tamper-evident E2SM-RC control actions", "responses": {"200": {"description": "Controls"}}}},
            "/ric/conflicts": {"get": {"summary": "Inspect Near-RT RIC conflict mitigation history", "responses": {"200": {"description": "Conflicts"}}}},
            "/ric/loop/tick": {"post": {"summary": "Execute one Near-RT + Non-RT RIC control cycle", "responses": {"200": {"description": "Tick report"}}}},
            "/ric/audit": {"get": {"summary": "Verify SHA-256 hash chain over control actions", "responses": {"200": {"description": "Audit integrity"}}}},
            "/ntn/evaluate": {"post": {"summary": "Evaluate 3GPP Rel-20 NTN LEO satellite links for beam handover & Doppler compensation", "responses": {"200": {"description": "NTN control actions & link diagnostics"}}}},
            "/wg11/compliance": {"get": {"summary": "Generate SHA-256 signed O-RAN WG11 zero-trust security & compliance report", "responses": {"200": {"description": "Signed WG11 compliance report"}}}},
            "/6g/ris/optimize": {"post": {"summary": "Optimize 6G Reconfigurable Intelligent Surface (RIS) cascaded link budget and phase-shift profile", "responses": {"200": {"description": "RIS link report & phase profile"}}}},
            "/6g/semantic/evaluate": {"post": {"summary": "Evaluate 6G AI-native semantic communication vs traditional bit-level link", "responses": {"200": {"description": "Semantic link comparison report"}}}},
            "/6g/thz/link-budget": {"post": {"summary": "Compute 6G sub-THz (100-300 GHz) molecular absorption & massive MIMO link budget", "responses": {"200": {"description": "Sub-THz link budget"}}}},
            "/6g/energy/optimize": {"post": {"summary": "Optimize 6G AI-RAN cell sleep modes (SM1-SM4) and CO2 savings", "responses": {"200": {"description": "Hourly energy plan"}}}},
            "/6g/isac/analyze": {"post": {"summary": "Analyze 6G ISAC radar range/velocity resolution, CRLB, and comm capacity", "responses": {"200": {"description": "ISAC link report"}}}},
            "/6g/cf-mimo/evaluate": {"post": {"summary": "Evaluate 6G user-centric Cell-Free Massive MIMO SE, cell-edge gain, and Option 7.2x fronthaul budget", "responses": {"200": {"description": "CF-mMIMO evaluation report"}}}},
            "/6g/pqc/assess": {"post": {"summary": "Assess NIST FIPS 203/204 Post-Quantum Cryptography handshake latency and O-RAN WG11 compliance", "responses": {"200": {"description": "PQC WG11 readiness report"}}}},
        },
    }
