# Security Policy

## O-RAN WG11 Zero-Trust Model
- **Fail-Closed xApp RBAC (`openran/security_wg11.py`):** Only explicitly registered xApps may issue allowlisted E2SM-RC control styles.
- **Availability Safety Invariant:** Cell sleep actions are blocked whenever they would leave fewer than `min_active_cells_per_sector` active cells.
- **Tamper-Evident Audit Trail:** Every applied, suppressed, or blocked E2SM-RC control is SHA-256 hashed in the RNIB SDL (`GET /ric/audit`).

## Reporting a Vulnerability
Report suspected vulnerabilities privately via **Security → Advisories** on [`nbajpai-code/6g`](https://github.com/nbajpai-code/6g/security).
