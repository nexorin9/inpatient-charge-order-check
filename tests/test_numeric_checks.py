"""T23 数值与目录类规则 R1/R5/R6/R7/R8 验收：正例 + 边界异常。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from icc.models.charge import NormalizedChargeRecord as R
from icc.rules.numeric_checks import (
    check_r1_daily_days,
    check_r5_date_window,
    check_r6_catalog,
    check_r7_frequency,
    check_r8_guide_price,
)


def _rec(**kw):
    base = dict(
        encounter_no="IP1", charge_no="ZD1", order_no="O1", item_code="0101",
        item_name="项目", class_code="甲", amount=Decimal("20.00"),
        charge_time=datetime(2026, 11, 10, 9), daily_flag=False, is_in_catalog=True,
        guide_price=Decimal("50.00"), admittime=datetime(2026, 11, 2, 10),
        dischtime=datetime(2026, 11, 20, 11), settlement_period="2026-11",
    )
    base.update(kw)
    return R(**base)


def test_r5_positive_late() -> None:
    f = check_r5_date_window(_rec(charge_time=datetime(2026, 11, 25, 8)))
    assert f and f.label == "费用日期不在住院期间" and f.rule_id == "R5"


def test_r5_boundary_grace_window() -> None:
    # 出院次日 09:00，在 +1 天宽限窗口内 → 不命中
    assert check_r5_date_window(_rec(charge_time=datetime(2026, 11, 21, 9))) is None


def test_r5_cross_month_settlement() -> None:
    # 结算期间跨月但费用日期在住院范围内 → 不命中
    assert check_r5_date_window(_rec(settlement_period="2026-12")) is None


def test_r8_positive_and_boundary() -> None:
    assert check_r8_guide_price(_rec(amount=Decimal("50.01")))
    assert check_r8_guide_price(_rec(amount=Decimal("80")))
    assert check_r8_guide_price(_rec(amount=Decimal("50.00"))) is None  # 相等不命中
    assert check_r8_guide_price(_rec(guide_price=None)) is None  # 缺字典不产出


def test_r6_positive_and_exemption() -> None:
    assert check_r6_catalog(_rec(is_in_catalog=False))
    assert check_r6_catalog(_rec(is_in_catalog=False, class_code="自费")) is None
    assert check_r6_catalog(_rec(is_in_catalog=False), catalog_available=False) is None


def test_r7_frequency_positive_and_missing_dict() -> None:
    recs = [_rec(charge_no=f"ZD{i}") for i in range(4)]
    found = check_r7_frequency(recs, {"0101": 3})
    assert len(found) == 1
    assert check_r7_frequency(recs, {}) == []  # 缺字典不产出


def test_r1_daily_days_positive_and_boundary() -> None:
    base = dict(daily_flag=True, admittime=datetime(2026, 11, 2, 10), dischtime=datetime(2026, 11, 5, 10))
    recs = [_rec(charge_no=f"ZD{i}", charge_time=datetime(2026, 11, 2 + i, 9), **base) for i in range(5)]
    found = check_r1_daily_days(recs)
    assert len(found) == 1
    equal = [_rec(charge_no=f"ZE{i}", charge_time=datetime(2026, 11, 2 + i, 9), **base) for i in range(3)]
    assert check_r1_daily_days(equal) == []


def test_decimal_not_float() -> None:
    f = check_r8_guide_price(_rec(amount=Decimal("50.01")))
    assert isinstance(f, object) and "0.01" in f.reason
