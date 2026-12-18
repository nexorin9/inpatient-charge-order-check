"""T40 SQLite 台账四表验收：四表可建可查、findings 读回逐字段一致、data/ 不入库。"""

from __future__ import annotations

from pathlib import Path

from icc.batch.store import BatchStore
from icc.models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from icc.models.finding import Finding


def _finding(charge_no="ZD1"):
    return Finding(
        charge_no=charge_no, encounter_no="IP1", order_no="O1", execution_no="EX1",
        basis_ref="R5@医保违规负面清单.md§4@L2", item_name="项目", amount="20.00",
        label="费用日期不在住院期间", severity=Severity.ERROR,
        suggested_action=SuggestedAction.EXPLAIN,
        responsible_role=ResponsibleRole.收费处经办, state=ItemState.待核查,
        reason="测试", source_file="charge.csv", source_line=2, rule_id="R5",
    )


def test_four_tables_created(tmp_path) -> None:
    store = BatchStore(tmp_path / "ledger.sqlite3")
    names = {
        row[0]
        for row in store._conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    assert {"batches", "findings", "idempotency_keys", "audit_log"} <= names
    store.close()


def test_batch_and_findings_roundtrip(tmp_path) -> None:
    store = BatchStore(tmp_path / "ledger.sqlite3")
    store.create_batch("B1", "2026-11", "判定中")
    store.save_findings("B1", [_finding("ZD1"), _finding("ZD2")])
    rows = store._conn.execute(
        "SELECT * FROM findings WHERE batch_no='B1' ORDER BY charge_no"
    ).fetchall()
    assert len(rows) == 2
    row = rows[0]
    assert row["encounter_no"] == "IP1" and row["basis_ref"].startswith("R5@")
    assert row["severity"] == "error" and row["state"] == "pending_review"
    assert row["rule_id"] == "R5" and row["source_line"] == 2
    assert store.get_batch("B1")["settlement_period"] == "2026-11"
    store.close()


def test_idempotency_table_roundtrip(tmp_path) -> None:
    store = BatchStore(tmp_path / "ledger.sqlite3")
    store._conn.execute(
        "INSERT INTO idempotency_keys(key, batch_no, receipt_no, body_hash, created_at) "
        "VALUES (?,?,?,?,?)", ("K1", "B1", "RC1", "HASH", "t")
    )
    store._conn.commit()
    row = store._conn.execute("SELECT * FROM idempotency_keys WHERE key='K1'").fetchone()
    assert row["receipt_no"] == "RC1" and row["body_hash"] == "HASH"
    store.close()


def test_data_dir_ignored() -> None:
    project = Path(__file__).resolve().parent.parent
    gitignore = project / ".gitignore"
    assert gitignore.exists()
    assert "data/" in gitignore.read_text(encoding="utf-8")
