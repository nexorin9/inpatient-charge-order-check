"""T21 三级实体绑定与歧义拒绝验收。"""

from __future__ import annotations

from icc.binding.keys import normalize_key
from icc.binding.resolver import resolve_bindings
from icc.models.charge import NormalizedChargeRecord as R
from datetime import datetime
from decimal import Decimal


def _record(charge_no: str, order_no=None, item_code="0101"):
    return R(
        encounter_no="IP1", charge_no=charge_no, order_no=order_no,
        item_code=item_code, item_name="项目", class_code="甲", amount=Decimal("1.00"),
        charge_time=datetime(2026, 11, 10, 9), daily_flag=False, is_in_catalog=True,
        admittime=datetime(2026, 11, 2), dischtime=datetime(2026, 11, 20),
        settlement_period="2026-11",
    )


def test_key_normalization() -> None:
    assert normalize_key(" ＡＢ１２ ") == "AB12"
    assert normalize_key(" ip-001 ") == "IP-001"


def test_direct_order_no_unique_binds() -> None:
    report = resolve_bindings(
        [_record("ZD1", order_no="O1")],
        orders=[{"encounter_no": "IP1", "order_no": "O1", "item_code": "0101"}],
    )
    assert report.ambiguous_count == 0
    assert report.results[0].order_no == "O1"


def test_one_to_many_ambiguous() -> None:
    report = resolve_bindings(
        [_record("ZD1", order_no="O1")],
        orders=[
            {"encounter_no": "IP1", "order_no": "O1", "item_code": "0101"},
            {"encounter_no": "IP1", "order_no": "O1", "item_code": "0101"},
        ],
    )
    assert report.ambiguous_count == 1
    assert report.results[0].order_no is None  # 不取第一条


def test_missing_order_no_ambiguous() -> None:
    report = resolve_bindings([_record("ZD1", order_no=None)])
    assert report.ambiguous_count == 1
    assert "缺医嘱号" in report.results[0].reason


def test_execution_one_to_many_ambiguous() -> None:
    report = resolve_bindings(
        [_record("ZD1", order_no="O1")],
        orders=[{"encounter_no": "IP1", "order_no": "O1", "item_code": "0101"}],
        executions=[
            {"order_no": "O1", "execution_no": "EX1"},
            {"order_no": "O1", "execution_no": "EX2"},
        ],
    )
    assert report.ambiguous_count == 1
    assert "执行记录" in report.results[0].reason


def test_ambiguous_count_in_summary() -> None:
    report = resolve_bindings([_record("ZD1"), _record("ZD2")])
    assert "歧义拒绝 2 条" in report.summary
