# Changelog

All notable changes to **6G Open RAN OSS Stack (`openran-6g`)** are documented in this file.
This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-24

### Added
- **O-RAN WG3 E2AP / E2SM-KPM v3.0 / E2SM-RC Core (`openran/models.py`, `openran/e2.py`):** Multi-band 6G E2 Node simulator (FR1 3.5 GHz, FR3 12.5 GHz, Sub-THz 140 GHz) with Option 7.2x split, 6G HRLLC latency, and ISAC sensing KPIs.
- **Persistent RNIB Shared Data Layer (`openran/sdl.py`):** Zero-dependency SQLite RNIB/SDL with SHA-256 tamper-evident E2SM-RC control audit ledger.
- **Near-RT RIC, Conflict Mitigation & 4 xApps (`openran/near_rt_ric.py`, `openran/xapps.py`):** Priority-based `ConflictMitigator` plus `TrafficSteeringXApp`, `SliceSlaXApp`, `EnergySleepXApp`, and `AnomalySecurityXApp`.
- **O-RAN WG11 Zero-Trust Security (`openran/security_wg11.py`):** Fail-closed xApp capability allowlists, sector blackout prevention guard, and HMAC-SHA256 control attestation.
- **SMO & Non-RT RIC (`openran/smo.py`, `openran/rapps.py`):** Schema-validated A1 Policy interface, O1 FCAPS KPI/alarm reporting, O2 O-Cloud GPU pool management, `EnergySavingRApp`, and `AiRanGpuSchedulerRApp` (AI-RAN Alliance GPU/baseband co-scheduling).
- **Control Plane REST API, Glass-Box RIC Console & Docker Lab (`openran/api.py`, `openran/console.html`, `Dockerfile`, `docker-compose.yml`):** Live interactive RIC dashboard, Prometheus `/metrics`, deterministic RIC benchmark (`benchmarks/run_ric_benchmark.py`), `openran-6g` CLI, and automated CI/Release pipelines.
