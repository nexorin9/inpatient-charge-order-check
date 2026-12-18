"""数据库只读视图 adapter（Oracle 方言）。

凭据读环境变量（HIS_DB_URL / HIS_DB_USER / HIS_DB_PASSWORD），无硬编码。
本模块默认用 SQLAlchemy 连真实视图；**本地替身库仅在 tests/ 数据层**——
:class:`DbViewAdapter` 接受任意 SQLAlchemy ``Engine``，测试注入 SQLite 内存库，
生产注入 Oracle 引擎，代码路径一致。

只读账号无权限 → PERMISSION_DENIED；视图改名或缺列 → COLUMN_MISSING 并报列名与视图名。
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from ..config import Config
from ..models.charge import NormalizedChargeRecord
from .base import ChargeAdapter
from .errors import ChargeAdapterError, ErrorCode

#: 五个只读视图（与 spec 集成面对齐）。
VIEWS: tuple[str, ...] = (
    "v_his_inpatient_charge",
    "v_his_inpatient_order",
    "v_his_execution_record",
    "v_his_admission",
    "v_his_price_catalog",
)

#: 费用视图必需列（缺任一即 COLUMN_MISSING）。
CHARGE_VIEW_COLUMNS: tuple[str, ...] = tuple(
    NormalizedChargeRecord.model_fields.keys()
)


def _parse_dt(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def _parse_decimal(value: object) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _row_to_record(row: dict[str, object], view_name: str) -> NormalizedChargeRecord:
    missing = [col for col in ("encounter_no", "charge_no", "item_code", "amount", "charge_time") if row.get(col) in (None, "")]
    if missing:
        raise ChargeAdapterError(
            code=ErrorCode.COLUMN_MISSING,
            source=view_name,
            missing_columns=tuple(missing),
            detail="视图行缺少必需列",
        )
    payload: dict[str, object] = dict(row)
    for key in ("amount", "guide_price"):
        if payload.get(key) not in (None, ""):
            payload[key] = _parse_decimal(payload[key])
        elif key == "guide_price":
            payload[key] = None
    for key in ("charge_time", "admittime", "dischtime", "order_start", "order_stop", "execution_time"):
        if payload.get(key) not in (None, ""):
            payload[key] = _parse_dt(payload[key])
        elif key in ("order_start", "order_stop", "execution_time"):
            payload[key] = None
    for key in ("daily_flag", "is_in_catalog"):
        value = payload.get(key)
        payload[key] = value if isinstance(value, bool) else str(value).strip() in ("1", "是", "true", "True")
    for key in ("order_no", "execution_no", "order_status"):
        if payload.get(key) == "":
            payload[key] = None
    return NormalizedChargeRecord(**payload)


class DbViewAdapter(ChargeAdapter):
    """只读视图取数适配器。"""

    def __init__(self, engine: Engine | None = None, config: Config | None = None) -> None:
        self.config = config or Config.from_env()
        if engine is not None:
            self.engine = engine
        else:
            if not self.config.his_db_url:
                raise ChargeAdapterError(
                    code=ErrorCode.PERMISSION_DENIED,
                    source="HIS_DB_URL",
                    detail="缺少 HIS_DB_URL，无法连接只读视图",
                )
            self.engine = create_engine(self.config.his_db_url)

    def fetch(self, settlement_period: str) -> list[NormalizedChargeRecord]:
        """从费用视图取数；权限错误与缺列显式抛错，不静默补默认值。"""
        view = "v_his_inpatient_charge"
        try:
            with self.engine.connect() as conn:
                result = conn.execute(
                    text(f"SELECT * FROM {view} WHERE settlement_period = :p"),
                    {"p": settlement_period},
                )
                columns = list(result.keys())
                missing = [c for c in CHARGE_VIEW_COLUMNS if c not in columns]
                if missing:
                    raise ChargeAdapterError(
                        code=ErrorCode.COLUMN_MISSING,
                        source=view,
                        missing_columns=tuple(missing),
                    )
                rows = [dict(zip(columns, r)) for r in result.fetchall()]
        except ChargeAdapterError:
            raise
        except Exception as exc:  # 权限 / 连接错误收敛为 PERMISSION_DENIED
            raise ChargeAdapterError(
                code=ErrorCode.PERMISSION_DENIED,
                source=view,
                detail=f"只读视图访问失败：{exc}",
            ) from exc
        if not rows:
            raise ChargeAdapterError(
                code=ErrorCode.EMPTY_BATCH, source=view, detail="结算期间无费用明细（当日未出账？）"
            )
        return [_row_to_record(row, view) for row in rows]
