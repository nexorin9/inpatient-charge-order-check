"""T24 存在性规则 R9/R10/R11 验收：强阳性/弱阳性/缺失分层。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from icc.models.charge import NormalizedChargeRecord as R
from icc.rules.existence_checks import (
    check_r10_drug_without_order,
    check_r11_existence,
    check_r4_fabricated,
    check_r9_unapproved_order,
)


def _rec(**kw):
    base = dict(
        encounter_no="IP1", charge_no="ZD1", order_no="O1", execution_no="EX1",
        item_code="0101", item_name="项目", class_code="甲", amount=Decimal("20.00"),
        charge_time=datetime(2026, 11, 10, 9), daily_flag=False, is_in_catalog=True,
        guide_price=Decimal("50.00"), order_status="已通过",
        admittime=datetime(2026, 11, 2, 10), dischtime=datetime(2026, 11, 20, 11),
        settlement_period="2026-11",
    )
    base.update(kw)
    return R(**base)


def test_r9_strong_positive() -> None:
    assert check_r9_unapproved_order(_rec(order_status="待审核"))
    assert check_r9_unapproved_order(_rec(order_status="已停用"))
    assert check_r9_unapproved_order(_rec(order_status="已通过")) is None


def test_r10_drug_without_order_strong_positive() -> None:
    assert check_r10_drug_without_order(_rec(class_code="甲", order_no=None, execution_no=None))
    assert check_r10_drug_without_order(_rec(class_code="乙", order_no=None, execution_no=None))


def test_r10_weak_positive_not_judged() -> None:
    # 药品无医嘱但有执行记录 → 弱阳性交模型，硬检不判
    assert check_r10_drug_without_order(_rec(class_code="甲", order_no=None, execution_no="EX1")) is None
    # 非药品无医嘱不命中
    assert check_r10_drug_without_order(_rec(class_code="诊疗", order_no=None, execution_no=None)) is None


def test_r4_layered() -> None:
    assert check_r4_fabricated(_rec(order_no=None, execution_no=None))  # 强阳性
    assert check_r4_fabricated(_rec(order_no=None, execution_no="EX1")) is None  # 弱阳性


def test_r11_missing_execution_only_warning() -> None:
    f = check_r11_existence(_rec(order_no="O1", execution_no=None))
    assert f and f.severity.value == "warning"
    assert "不代表未执行" in f.reason


def test_r11_invalid_anchor_is_error() -> None:
    f = check_r11_existence(_rec(execution_no="EX-INVALID-FORMAT"))
    assert f and f.severity.value == "error"
