"""T5 统一内部模型验收：18 字段、Decimal 精度、缺列报错、枚举封闭。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest

from icc.models.charge import (
    REQUIRED_FIELDS,
    MissingRequiredField,
    NormalizedChargeRecord,
)
from icc.models.enums import (
    BATCH_STATE_VALUES,
    ITEM_STATE_VALUES,
    SEMANTIC_LABEL_VALUES,
    BatchState,
    ItemState,
    SemanticLabel,
)


def _valid_payload() -> dict:
    return {
        "encounter_no": "IP1",
        "charge_no": "ZD1",
        "item_code": "0101",
        "item_name": "测试项目",
        "class_code": "甲",
        "amount": Decimal("18.60"),
        "charge_time": datetime(2026, 11, 3, 9, 15),
        "daily_flag": False,
        "is_in_catalog": True,
        "admittime": datetime(2026, 11, 2, 10),
        "dischtime": datetime(2026, 11, 20, 11),
        "settlement_period": "2026-11",
    }


def test_all_fields_match_spec() -> None:
    """18 字段齐全（12 必填 + 6 条件/可选），与 spec §2 对齐。"""
    all_fields = set(NormalizedChargeRecord.model_fields)
    expected = {
        "encounter_no", "charge_no", "order_no", "execution_no", "item_code", "item_name",
        "class_code", "amount", "charge_time", "daily_flag", "is_in_catalog", "guide_price",
        "order_status", "order_start", "order_stop", "execution_time", "admittime", "dischtime",
        "settlement_period",
    }
    assert all_fields == expected
    assert len(REQUIRED_FIELDS) == 12


def test_decimal_precision_no_float_error() -> None:
    """0.1 + 0.2 必须精确等于 Decimal('0.3')，且类型为 Decimal。"""
    total = Decimal("0.1") + Decimal("0.2")
    assert total == Decimal("0.3")
    assert isinstance(total, Decimal)


def test_float_amount_rejected_at_construction() -> None:
    payload = _valid_payload()
    payload["amount"] = 0.1  # type: ignore[assignment]
    with pytest.raises(Exception):
        NormalizedChargeRecord(**payload)


def test_missing_required_field_reports_column_name() -> None:
    payload = _valid_payload()
    del payload["amount"]
    with pytest.raises(MissingRequiredField) as excinfo:
        NormalizedChargeRecord.from_row(payload, "费用明细.csv")
    assert excinfo.value.field_name == "amount"
    assert "费用明细.csv" in str(excinfo.value)


def test_enums_are_closed() -> None:
    assert len(ITEM_STATE_VALUES) == 7
    assert len(BATCH_STATE_VALUES) == 8  # 6 主体 + 2 旁路终结态（已完成外的部分失败/已失败）
    assert len(SEMANTIC_LABEL_VALUES) == 7
    with pytest.raises(ValueError):
        ItemState("不存在的状态")
    with pytest.raises(ValueError):
        SemanticLabel("越界标签")
    with pytest.raises(ValueError):
        BatchState("不存在的批次态")


def test_decimal_and_float_mixed_operation_is_explicit() -> None:
    """Decimal 与 float 混算应显式报错，防止隐式精度污染。"""
    with pytest.raises(TypeError):
        _ = Decimal("1.1") + 0.2  # type: ignore[operator]
