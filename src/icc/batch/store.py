"""SQLite 台账四表：batches / findings / idempotency_keys / audit_log。

落 data/ 目录（.gitignore 排除）。表结构与 models 字段对齐；findings 存四元锚点 +
标签 + 严重度 + 状态 + 依据条款号。写入失败抛错不吞异常（异常由调用方计入摘要）。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from ..models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from ..models.finding import Finding

DEFAULT_DB = Path("data") / "ledger.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS batches (
    batch_no      TEXT PRIMARY KEY,
    settlement_period TEXT NOT NULL,
    state         TEXT NOT NULL,
    summary       TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS findings (
    charge_no     TEXT NOT NULL,
    batch_no      TEXT NOT NULL,
    encounter_no  TEXT NOT NULL,
    order_no      TEXT,
    execution_no  TEXT,
    basis_ref     TEXT NOT NULL,
    item_name     TEXT NOT NULL,
    amount        TEXT NOT NULL,
    label         TEXT NOT NULL,
    severity      TEXT NOT NULL,
    suggested_action TEXT NOT NULL,
    responsible_role TEXT NOT NULL,
    state         TEXT NOT NULL,
    reason        TEXT NOT NULL DEFAULT '',
    source_file   TEXT,
    source_line   INTEGER,
    rule_id       TEXT,
    PRIMARY KEY (batch_no, charge_no)
);
CREATE TABLE IF NOT EXISTS idempotency_keys (
    key           TEXT PRIMARY KEY,
    batch_no      TEXT NOT NULL,
    receipt_no    TEXT NOT NULL,
    body_hash     TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    seq           INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_no      TEXT NOT NULL,
    item_key      TEXT NOT NULL,
    action        TEXT NOT NULL,
    operator_code TEXT NOT NULL,
    timestamp     TEXT NOT NULL,
    before_state  TEXT NOT NULL,
    after_state   TEXT NOT NULL,
    detail        TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_findings_batch ON findings(batch_no);
CREATE INDEX IF NOT EXISTS idx_audit_batch ON audit_log(batch_no);
"""

FINDING_COLUMNS = (
    "charge_no", "encounter_no", "order_no", "execution_no", "basis_ref",
    "item_name", "amount", "label", "severity", "suggested_action",
    "responsible_role", "state", "reason", "source_file", "source_line", "rule_id",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class BatchStore:
    """批次台账（SQLite）。不吞写入异常。"""

    def __init__(self, db_path: str | Path = DEFAULT_DB) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def create_batch(
        self, batch_no: str, settlement_period: str, state: str, summary: str = ""
    ) -> None:
        self._conn.execute(
            "INSERT INTO batches(batch_no, settlement_period, state, summary, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (batch_no, settlement_period, state, summary, _now()),
        )
        self._conn.commit()

    def set_batch_state(self, batch_no: str, state: str, summary: str | None = None) -> None:
        if summary is None:
            self._conn.execute("UPDATE batches SET state = ? WHERE batch_no = ?", (state, batch_no))
        else:
            self._conn.execute(
                "UPDATE batches SET state = ?, summary = ? WHERE batch_no = ?",
                (state, summary, batch_no),
            )
        self._conn.commit()

    def get_batch(self, batch_no: str) -> sqlite3.Row | None:
        return self._conn.execute(
            "SELECT * FROM batches WHERE batch_no = ?", (batch_no,)
        ).fetchone()

    def save_findings(self, batch_no: str, findings: list[Finding]) -> None:
        rows = []
        for f in findings:
            rows.append(
                (
                    f.charge_no, batch_no, f.encounter_no, f.order_no, f.execution_no,
                    f.basis_ref, f.item_name, f.amount, f.label, f.severity.value,
                    f.suggested_action.value, f.responsible_role.value, f.state.value,
                    f.reason, f.source_file, f.source_line, f.rule_id,
                )
            )
        self._conn.executemany(
            "INSERT OR REPLACE INTO findings("
            + ",".join(("charge_no", "batch_no") + FINDING_COLUMNS[1:])
            + ") VALUES ("
            + ",".join("?" for _ in range(len(FINDING_COLUMNS) + 1))
            + ")",
            rows,
        )
        self._conn.commit()

    def load_findings(self, batch_no: str) -> list[Finding]:
        cursor = self._conn.execute(
            "SELECT " + ",".join(FINDING_COLUMNS) + " FROM findings WHERE batch_no = ?",
            (batch_no,),
        )
        return [
            Finding(
                charge_no=row["charge_no"],
                encounter_no=row["encounter_no"],
                order_no=row["order_no"],
                execution_no=row["execution_no"],
                basis_ref=row["basis_ref"],
                item_name=row["item_name"],
                amount=row["amount"],
                label=row["label"],
                severity=Severity(row["severity"]),
                suggested_action=SuggestedAction(row["suggested_action"]),
                responsible_role=ResponsibleRole(row["responsible_role"]),
                state=ItemState(row["state"]),
                reason=row["reason"],
                source_file=row["source_file"],
                source_line=row["source_line"],
                rule_id=row["rule_id"],
            )
            for row in cursor.fetchall()
        ]

    def put_idempotency(
        self, key: str, batch_no: str, receipt_no: str, body_hash: str
    ) -> None:
        self._conn.execute(
            "INSERT INTO idempotency_keys(key, batch_no, receipt_no, body_hash, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (key, batch_no, receipt_no, body_hash, _now()),
        )
        self._conn.commit()

    def get_idempotency(self, key: str) -> sqlite3.Row | None:
        return self._conn.execute(
            "SELECT * FROM idempotency_keys WHERE key = ?", (key,)
        ).fetchone()

    def append_audit(
        self,
        batch_no: str,
        item_key: str,
        action: str,
        operator_code: str,
        before_state: str,
        after_state: str,
        detail: str = "",
    ) -> int:
        cursor = self._conn.execute(
            "INSERT INTO audit_log(batch_no, item_key, action, operator_code, timestamp, "
            "before_state, after_state, detail) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (batch_no, item_key, action, operator_code, _now(), before_state, after_state, detail),
        )
        self._conn.commit()
        return int(cursor.lastrowid or 0)

    def audit_rows(self, batch_no: str) -> list[sqlite3.Row]:
        return self._conn.execute(
            "SELECT * FROM audit_log WHERE batch_no = ? ORDER BY seq", (batch_no,)
        ).fetchall()

    def table_names(self) -> set[str]:
        rows = self._conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        return {row["name"] for row in rows}
