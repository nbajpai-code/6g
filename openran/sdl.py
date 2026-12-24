"""
O-RAN Shared Data Layer (SDL) & Radio Network Information Base (RNIB).

Zero-dependency SQLite persistence layer storing E2 Nodes, E2SM-KPM metrics,
A1 policies, tamper-evident SHA-256 E2SM-RC control audit logs, O1 alarms,
and O2 O-Cloud compute pools.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional, Union

from openran.models import A1Policy, CellMetricsKPM, E2ControlAction, E2Node, O1Alarm, OCloudNode


def compute_control_hash(
    control_id: str, xapp_name: str, node_id: str, action_type: str, params_json: str, status: str
) -> str:
    payload = f"{control_id}|{xapp_name}|{node_id}|{action_type}|{params_json}|{status}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class SharedDataLayer:
    """SQLite-backed RNIB / SDL shared across Near-RT RIC, xApps, and SMO."""

    def __init__(self, db_path: Union[str, Path] = ":memory:") -> None:
        self.db_path = str(db_path)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS e2_nodes (
                node_id TEXT PRIMARY KEY,
                ran_function TEXT NOT NULL,
                cell_id TEXT NOT NULL,
                sector_id TEXT NOT NULL,
                band TEXT NOT NULL,
                freq_ghz REAL NOT NULL,
                bandwidth_mhz INTEGER NOT NULL,
                split_option TEXT NOT NULL,
                state TEXT NOT NULL,
                max_tx_power_w REAL NOT NULL,
                slice_quotas_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS kpm_indications (
                indication_id TEXT PRIMARY KEY,
                node_id TEXT NOT NULL,
                cell_id TEXT NOT NULL,
                sector_id TEXT NOT NULL,
                band TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS a1_policies (
                policy_id TEXT PRIMARY KEY,
                policy_type_id TEXT NOT NULL,
                scope_json TEXT NOT NULL,
                statement_json TEXT NOT NULL,
                enforced INTEGER NOT NULL,
                created_by TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS e2_controls (
                control_id TEXT PRIMARY KEY,
                xapp_name TEXT NOT NULL,
                node_id TEXT NOT NULL,
                cell_id TEXT NOT NULL,
                action_type TEXT NOT NULL,
                params_json TEXT NOT NULL,
                priority INTEGER NOT NULL,
                status TEXT NOT NULL,
                reason TEXT NOT NULL,
                sha256_hash TEXT NOT NULL,
                timestamp TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS o1_alarms (
                alarm_id TEXT PRIMARY KEY,
                source_node_id TEXT NOT NULL,
                severity TEXT NOT NULL,
                alarm_type TEXT NOT NULL,
                description TEXT NOT NULL,
                cleared INTEGER NOT NULL,
                raised_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS ocloud_nodes (
                ocloud_id TEXT PRIMARY KEY,
                site_name TEXT NOT NULL,
                total_gpu_units REAL NOT NULL,
                ran_allocated_gpu REAL NOT NULL,
                ai_workload_gpu REAL NOT NULL,
                power_budget_watts REAL NOT NULL,
                status TEXT NOT NULL
            );
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    # --- E2 Nodes (RNIB) ---
    def upsert_node(self, node: E2Node) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO e2_nodes
            (node_id, ran_function, cell_id, sector_id, band, freq_ghz, bandwidth_mhz,
             split_option, state, max_tx_power_w, slice_quotas_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                node.node_id,
                node.ran_function,
                node.cell_id,
                node.sector_id,
                node.band,
                node.freq_ghz,
                node.bandwidth_mhz,
                node.split_option,
                node.state,
                node.max_tx_power_w,
                json.dumps(node.slice_quotas),
            ),
        )
        self._conn.commit()

    def list_nodes(self) -> List[E2Node]:
        rows = self._conn.execute("SELECT * FROM e2_nodes ORDER BY node_id ASC").fetchall()
        return [
            E2Node(
                node_id=r["node_id"],
                ran_function=r["ran_function"],
                cell_id=r["cell_id"],
                sector_id=r["sector_id"],
                band=r["band"],
                freq_ghz=float(r["freq_ghz"]),
                bandwidth_mhz=int(r["bandwidth_mhz"]),
                split_option=r["split_option"],
                state=r["state"],
                max_tx_power_w=float(r["max_tx_power_w"]),
                slice_quotas=json.loads(r["slice_quotas_json"]),
            )
            for r in rows
        ]

    def get_node(self, node_id: str) -> Optional[E2Node]:
        for n in self.list_nodes():
            if n.node_id == node_id:
                return n
        return None

    # --- E2SM-KPM Telemetry ---
    def record_kpm(self, kpm: CellMetricsKPM) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO kpm_indications
            (indication_id, node_id, cell_id, sector_id, band, timestamp, payload_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                kpm.indication_id,
                kpm.node_id,
                kpm.cell_id,
                kpm.sector_id,
                kpm.band,
                kpm.timestamp,
                json.dumps(kpm.to_dict()),
            ),
        )
        self._conn.commit()

    def list_kpm(self, *, node_id: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        if node_id:
            rows = self._conn.execute(
                "SELECT payload_json FROM kpm_indications WHERE node_id = ? ORDER BY rowid DESC LIMIT ?",
                (node_id, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT payload_json FROM kpm_indications ORDER BY rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [json.loads(r["payload_json"]) for r in rows]

    # --- A1 Policies ---
    def upsert_policy(self, policy: A1Policy) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO a1_policies
            (policy_id, policy_type_id, scope_json, statement_json, enforced, created_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                policy.policy_id,
                policy.policy_type_id,
                json.dumps(policy.scope),
                json.dumps(policy.statement),
                1 if policy.enforced else 0,
                policy.created_by,
                policy.updated_at,
            ),
        )
        self._conn.commit()

    def list_policies(self, *, policy_type_id: Optional[str] = None) -> List[A1Policy]:
        if policy_type_id:
            rows = self._conn.execute(
                "SELECT * FROM a1_policies WHERE policy_type_id = ? ORDER BY policy_id ASC",
                (policy_type_id,),
            ).fetchall()
        else:
            rows = self._conn.execute("SELECT * FROM a1_policies ORDER BY policy_id ASC").fetchall()
        return [
            A1Policy(
                policy_id=r["policy_id"],
                policy_type_id=r["policy_type_id"],
                scope=json.loads(r["scope_json"]),
                statement=json.loads(r["statement_json"]),
                enforced=bool(r["enforced"]),
                created_by=r["created_by"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def get_policy(self, policy_id: str) -> Optional[A1Policy]:
        row = self._conn.execute(
            "SELECT * FROM a1_policies WHERE policy_id = ?", (policy_id,)
        ).fetchone()
        if row is None:
            return None
        return A1Policy(
            policy_id=row["policy_id"],
            policy_type_id=row["policy_type_id"],
            scope=json.loads(row["scope_json"]),
            statement=json.loads(row["statement_json"]),
            enforced=bool(row["enforced"]),
            created_by=row["created_by"],
            updated_at=row["updated_at"],
        )

    def delete_policy(self, policy_id: str) -> bool:
        cur = self._conn.execute("DELETE FROM a1_policies WHERE policy_id = ?", (policy_id,))
        self._conn.commit()
        return cur.rowcount > 0

    # --- E2SM-RC Control Audit Ledger ---
    def record_control(self, action: E2ControlAction, *, status: str) -> Dict[str, Any]:
        params_json = json.dumps(action.parameters, sort_keys=True)
        digest = compute_control_hash(
            action.control_id, action.xapp_name, action.node_id, action.action_type, params_json, status
        )
        self._conn.execute(
            """
            INSERT OR REPLACE INTO e2_controls
            (control_id, xapp_name, node_id, cell_id, action_type, params_json, priority, status, reason, sha256_hash, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                action.control_id,
                action.xapp_name,
                action.node_id,
                action.cell_id,
                action.action_type,
                params_json,
                action.priority,
                status,
                action.reason,
                digest,
                action.timestamp,
            ),
        )
        self._conn.commit()
        return {**action.to_dict(), "status": status, "sha256_hash": digest}

    def list_controls(self, *, limit: int = 100) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM e2_controls ORDER BY rowid DESC LIMIT ?", (limit,)
        ).fetchall()
        return [
            {
                "control_id": r["control_id"],
                "xapp_name": r["xapp_name"],
                "node_id": r["node_id"],
                "cell_id": r["cell_id"],
                "action_type": r["action_type"],
                "parameters": json.loads(r["params_json"]),
                "priority": int(r["priority"]),
                "status": r["status"],
                "reason": r["reason"],
                "sha256_hash": r["sha256_hash"],
                "timestamp": r["timestamp"],
            }
            for r in rows
        ]

    def verify_control_audit_integrity(self) -> Dict[str, Any]:
        rows = self._conn.execute("SELECT * FROM e2_controls").fetchall()
        tampered: List[str] = []
        for r in rows:
            expected = compute_control_hash(
                r["control_id"],
                r["xapp_name"],
                r["node_id"],
                r["action_type"],
                r["params_json"],
                r["status"],
            )
            if expected != r["sha256_hash"]:
                tampered.append(r["control_id"])
        return {
            "total_controls": len(rows),
            "tampered_controls": tampered,
            "integrity_verified": len(tampered) == 0,
        }

    # --- O1 Alarms ---
    def record_alarm(self, alarm: O1Alarm) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO o1_alarms
            (alarm_id, source_node_id, severity, alarm_type, description, cleared, raised_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                alarm.alarm_id,
                alarm.source_node_id,
                alarm.severity,
                alarm.alarm_type,
                alarm.description,
                1 if alarm.cleared else 0,
                alarm.raised_at,
            ),
        )
        self._conn.commit()

    def list_alarms(self, *, active_only: bool = False) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM o1_alarms"
        if active_only:
            sql += " WHERE cleared = 0"
        sql += " ORDER BY rowid DESC"
        rows = self._conn.execute(sql).fetchall()
        return [
            {
                "alarm_id": r["alarm_id"],
                "source_node_id": r["source_node_id"],
                "severity": r["severity"],
                "alarm_type": r["alarm_type"],
                "description": r["description"],
                "cleared": bool(r["cleared"]),
                "raised_at": r["raised_at"],
            }
            for r in rows
        ]

    # --- O2 O-Cloud Nodes ---
    def upsert_ocloud(self, node: OCloudNode) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO ocloud_nodes
            (ocloud_id, site_name, total_gpu_units, ran_allocated_gpu, ai_workload_gpu, power_budget_watts, status)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                node.ocloud_id,
                node.site_name,
                node.total_gpu_units,
                node.ran_allocated_gpu,
                node.ai_workload_gpu,
                node.power_budget_watts,
                node.status,
            ),
        )
        self._conn.commit()

    def list_ocloud(self) -> List[OCloudNode]:
        rows = self._conn.execute("SELECT * FROM ocloud_nodes ORDER BY ocloud_id ASC").fetchall()
        return [
            OCloudNode(
                ocloud_id=r["ocloud_id"],
                site_name=r["site_name"],
                total_gpu_units=float(r["total_gpu_units"]),
                ran_allocated_gpu=float(r["ran_allocated_gpu"]),
                ai_workload_gpu=float(r["ai_workload_gpu"]),
                power_budget_watts=float(r["power_budget_watts"]),
                status=r["status"],
            )
            for r in rows
        ]
