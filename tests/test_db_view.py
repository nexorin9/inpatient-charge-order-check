"""T7 DB 视图 adapter 验收：本地替身库逐字段正确 + 权限/缺列失败路径。"""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text

from icc.adapters.db_view import DbViewAdapter
from icc.adapters.errors import ChargeAdapterError, ErrorCode
from icc.config import Config
from icc.models.charge import NormalizedChargeRecord as R

COLS = tuple(R.model_fields.keys())


def _sample_row(charge_no: str = "ZD-DB-001") -> dict:
    return {
        "encounter_no": "IP-DB-001", "charge_no": charge_no, "order_no": "O-DB-001",
        "execution_no": "EX-DB-001", "item_code": "0101010001", "item_name": "测试项目",
        "class_code": "甲", "amount": "18.60", "charge_time": "2026-11-10 09:00:00",
        "daily_flag": 1, "is_in_catalog": 1, "guide_price": "50.00", "order_status": "已通过",
        "order_start": "2026-11-10 08:00:00", "order_stop": None, "execution_time": "2026-11-10 08:30:00",
        "admittime": "2026-11-02 10:00:00", "dischtime": "2026-11-20 11:00:00",
        "settlement_period": "2026-11",
    }


def _make_engine(row: dict | None = None, columns: tuple[str, ...] = COLS):
    engine = create_engine("sqlite:///:memory:")
    data = row or _sample_row()
    col_sql = ", ".join(f"{c} TEXT" for c in columns)
    with engine.begin() as conn:
        conn.execute(text(f"CREATE TABLE v_his_inpatient_charge ({col_sql})"))
        values = [data.get(c) for c in columns]
        placeholders = ", ".join(":" + c for c in columns)
        conn.execute(
            text(f"INSERT INTO v_his_inpatient_charge VALUES ({placeholders})"),
            dict(zip(columns, values)),
        )
    return engine


def test_view_to_record_fieldwise_correct() -> None:
    adapter = DbViewAdapter(engine=_make_engine())
    records = adapter.fetch("2026-11")
    assert len(records) == 1
    rec = records[0]
    assert rec.encounter_no == "IP-DB-001"
    assert rec.amount == Decimal("18.60")
    assert rec.daily_flag is True
    assert rec.is_in_catalog is True


def test_missing_column_reports_name() -> None:
    row = _sample_row()
    bad = {k: v for k, v in row.items() if k != "guide_price"}
    # 用完整列建表但少一列数据 → 视图列缺 guide_price
    engine = _make_engine(bad, tuple(c for c in COLS if c != "guide_price"))
    adapter = DbViewAdapter(engine=engine)
    with pytest.raises(ChargeAdapterError) as excinfo:
        adapter.fetch("2026-11")
    assert excinfo.value.code == ErrorCode.COLUMN_MISSING
    assert "guide_price" in excinfo.value.missing_columns


def test_permission_denied() -> None:
    engine = create_engine("sqlite:///:memory:")
    # 视图不存在 → 收敛为 PERMISSION_DENIED
    adapter = DbViewAdapter(engine=engine)
    with pytest.raises(ChargeAdapterError) as excinfo:
        adapter.fetch("2026-11")
    assert excinfo.value.code == ErrorCode.PERMISSION_DENIED


def test_config_reads_env() -> None:
    cfg = Config.from_env({"HIS_DB_URL": "x", "MODEL_TIMEOUT": "45", "MODEL_MAX_RETRIES": "5"})
    assert cfg.his_db_url == "x"
    assert cfg.model_timeout == 45.0
    assert cfg.model_max_retries == 5
