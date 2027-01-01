# Changelog

All notable changes to **6G Open RAN OSS Stack (`openran-6g`)** are documented in this file.
This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.6.0] - 2027-01-01

### Added
- **6G Cell-Free Massive MIMO (CF-mMIMO) User-Centric Cluster & Fronthaul Optimizer (`openran/cell_free_mimo.py`, `POST /6g/cf-mimo/evaluate`, `openran-6g cf-mimo-eval`):** Models distributed O-RU Access Point grids with 3GPP UMi large-scale fading, dynamic user-centric top-K AP clustering, coherent Maximum Ratio (MR) vs Local MMSE (L-MMSE) combining, pilot-contamination penalties, 5th-percentile cell-edge spectral-efficiency gain over single-AP cellular baselines, and Option 7.2x eCPRI fronthaul bandwidth budgeting.
- **6G Post-Quantum Cryptography (PQC) O-RAN WG11 Readiness & Handshake Budget Analyzer (`openran/pqc_wg11.py`, `POST /6g/pqc/assess`, `openran-6g pqc-assess`):** Evaluates NIST FIPS 203 (`ML-KEM-512/768/1024`, hybrid `X25519+ML-KEM-768`) and FIPS 204 (`ML-DSA-44/65/87`) mutual TLS 1.3 wire sizes, MTU packet fragmentation, crypto CPU latency, Harvest-Now-Decrypt-Later (HNDL) quantum risk scores, and O-RAN WG11 control/management interface SLAs (`E2`, `A1`, `O1`, `O2`, `F1_C`, `OPEN_FRONTHAUL_M_PLANE`) with SHA-256 policy attestation digests.
- **11-Gate Deterministic 6G RIC Benchmark (`benchmarks/run_ric_benchmark.py`) & OpenAPI 3.1.0 Wiring (`openran/openapi.py`):** Added CF-mMIMO cell-edge/fronthaul and PQC WG11 E2 handshake SLA verification gates plus OpenAPI 3.1.0 schema entries for `/6g/cf-mimo/evaluate` and `/6g/pqc/assess`.

## [1.5.0] - 2026-12-29

### Added
- **6G Reconfigurable Intelligent Surface (RIS) Smart Radio Environment Optimizer (`openran/ris_controller.py`, `POST /6g/ris/optimize`, `openran-6g ris-opt`):** Models cascaded gNB–RIS–UE path loss with coherent $N^2$ array gain, discrete $b$-bit PIN/varactor phase quantization loss ($\operatorname{sinc}^2$ efficiency), progressive ULA phase-shift profile synthesis, active RIS amplification, and NLoS outage recovery gain.
- **6G AI-Native Semantic Communications & Goal-Oriented Compression Engine (`openran/semantic_comm.py`, `POST /6g/semantic/evaluate`, `openran-6g semantic-eval`):** Models IMT-2030 task-oriented semantic compression (`HOLOGRAPHIC_XR`, `DIGITAL_TWIN_TELEMETRY`, `AUTONOMOUS_V2X`, `VOICE_NEURAL_CODEC`), low-SNR semantic cliff advantage over bit-level LDPC, E2E latency SLA checks, and automatic `PURE_SEMANTIC` / `HYBRID_SEMANTIC` / `BIT_LEVEL` mode selection.
- **Unified 6G Control-Plane API & OpenAPI 3.1.0 Wiring (`openran/api.py`, `openran/openapi.py`):** Exposed `POST /6g/ris/optimize`, `POST /6g/semantic/evaluate`, `POST /6g/thz/link-budget`, `POST /6g/energy/optimize`, and `POST /6g/isac/analyze` with full OpenAPI 3.1.0 schema entries.

## [1.4.0] - 2026-12-25

### Added
- **6G AI-RAN Cell Sleep-Mode (SM1–SM4) Energy-Saving Optimizer (`openran/energy_saver.py`, #23, #26):** Models 3GPP Rel-19/20 micro/deep cell sleep modes, wake-up latency SLAs, and hourly kWh/CO2 savings.
- **6G Joint Sensing & Communications (ISAC) Radar-Link Analyzer (`openran/isac_radar.py`, #24, #27):** Evaluates range/velocity resolution, CRLB estimation std, Shannon communication capacity, and ISAC Pareto index.

## [1.3.0] - 2026-12-25

### Added
- **6G Sub-THz Propagation & Molecular Absorption Link Budget Engine (`openran/thz_channel.py`, #20):** Models 100–300 GHz FSPL, 183 GHz H2O resonance attenuation, ultra-massive MIMO array gains, SNR, and Shannon throughput in Gbps.
- **O-RAN Non-RT RIC R1 rApp Conflict Mitigation Engine (`openran/rapp_conflict.py`, #21):** Detects direct parameter divergence and indirect energy-vs-QoS/mobility conflicts across concurrent rApps with SMO priority resolution and SHA-256 audit digests.

## [1.2.0] - 2026-12-25

### Added
- **3GPP Rel-20 NTN LEO Satellite Beam-Handover & Doppler xApp (`openran/ntn_xapp.py`, `POST /ntn/evaluate`, `openran-6g ntn-sim`, #17):** Models LEO slant-range, propagation RTT, Ka/S-band Doppler pre-compensation, elevation-triggered conditional beam handovers (`CONTROL_NTN_BEAM_HANDOVER`), and O1 blackout-risk alarms.
- **OpenAPI 3.1.0 Spec & WG11 Zero-Trust Compliance Auditor (`openran/openapi.py`, `openran/wg11_audit.py`, `GET /openapi.json`, `GET /wg11/compliance`, `openran-6g compliance`, #18):** Machine-readable OpenAPI 3.1.0 schema and SHA-256 signed WG11 compliance reports verifying control hash-chain integrity, zero-blackout sector coverage, and RF-jamming quarantine posture.
- **9-Gate RIC Benchmark (`benchmarks/run_ric_benchmark.py`):** Extended deterministic benchmark with NTN LEO handover/Doppler and WG11 compliance attestation gates.

## [1.1.0] - 2026-12-24

### Added
- **3GPP Rel-20 ISAC Sensing & Mobility Handover xApps (`openran/xapps.py`, `openran/models.py`, `openran/e2.py`):** Added `IsacSensingXApp` (Sub-THz beam obstruction detection & re-steering with `ORAN_IsacSensing_6G_1.0` A1 policy and `ISAC_BEAM_OBSTRUCTION` O1 alarms) and `MobilityHandoverXApp` (high-velocity A3 offset / TTT tuning distinct from WG11 RF jamming), plus `isac_obstruction` and `mobility_wave` E2 simulator scenarios.
- **O-RAN WG3 E2AP v3.0 Wire Framing Codec (`openran/e2ap_codec.py`):** Deterministic length-prefixed binary framing (`E2AP` magic + payload length + CRC32 trailer + optional WG11 HMAC-SHA256 attestation) for `E2SetupRequest`, `RICIndication`, `RICControlRequest`, and `RICControlAcknowledge`.
- **Full A1 Policy Lifecycle CRUD & O2 O-Cloud Scaling (`openran/api.py`, `openran/smo.py`, `openran/sdl.py`):** Added `GET`/`PUT`/`DELETE /a1-p/policies/{policy_id}`, `POST /o2/ocloud/scale`, and `POST /e2/codec/roundtrip`.
- **7-Gate RIC Evaluation Benchmark (`benchmarks/run_ric_benchmark.py`):** Extended deterministic benchmark with ISAC beam recovery, mobility handover stabilization, and E2AP wire framing verification gates.

## [1.0.0] - 2026-12-24

### Added
- **O-RAN WG3 E2AP / E2SM-KPM v3.0 / E2SM-RC Core (`openran/models.py`, `openran/e2.py`):** Multi-band 6G E2 Node simulator (FR1 3.5 GHz, FR3 12.5 GHz, Sub-THz 140 GHz) with Option 7.2x split, 6G HRLLC latency, and ISAC sensing KPIs.
- **Persistent RNIB Shared Data Layer (`openran/sdl.py`):** Zero-dependency SQLite RNIB/SDL with SHA-256 tamper-evident E2SM-RC control audit ledger.
- **Near-RT RIC, Conflict Mitigation & 4 xApps (`openran/near_rt_ric.py`, `openran/xapps.py`):** Priority-based `ConflictMitigator` plus `TrafficSteeringXApp`, `SliceSlaXApp`, `EnergySleepXApp`, and `AnomalySecurityXApp`.
- **O-RAN WG11 Zero-Trust Security (`openran/security_wg11.py`):** Fail-closed xApp capability allowlists, sector blackout prevention guard, and HMAC-SHA256 control attestation.
- **SMO & Non-RT RIC (`openran/smo.py`, `openran/rapps.py`):** Schema-validated A1 Policy interface, O1 FCAPS KPI/alarm reporting, O2 O-Cloud GPU pool management, `EnergySavingRApp`, and `AiRanGpuSchedulerRApp` (AI-RAN Alliance GPU/baseband co-scheduling).
- **Control Plane REST API, Glass-Box RIC Console & Docker Lab (`openran/api.py`, `openran/console.html`, `Dockerfile`, `docker-compose.yml`):** Live interactive RIC dashboard, Prometheus `/metrics`, deterministic RIC benchmark (`benchmarks/run_ric_benchmark.py`), `openran-6g` CLI, and automated CI/Release pipelines.
