"""取数适配层协议（ChargeAdapter）：三种形态共用一个接口。

    fetch(settlement_period) -> list[NormalizedChargeRecord]

三形态（DB 视图 / 文件投递 / 正式接口）产出必须逐字段相等；conformance 测试据此对拍。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..models.charge import NormalizedChargeRecord


@runtime_checkable
class ChargeAdapter(Protocol):
    """取数适配器统一协议。"""

    def fetch(self, settlement_period: str) -> list[NormalizedChargeRecord]:
        """按结算期间取数，产出统一内部结构。"""
        ...


def assert_same_records(
    left: list[NormalizedChargeRecord],
    right: list[NormalizedChargeRecord],
) -> None:
    """逐字段相等断言（金额按字符串比，避免 float 误差；顺序无关）。

    差异只允许出现在条件必填字段（order_no / execution_no / guide_price /
    order_status / order_start / order_stop / execution_time）。
    """
    assert len(left) == len(right), f"记录数不等：{len(left)} != {len(right)}"
    lmap = {r.charge_no: r for r in left}
    rmap = {r.charge_no: r for r in right}
    assert set(lmap) == set(rmap), "费用行号集合不等"
    for charge_no, lrec in lmap.items():
        rrec = rmap[charge_no]
        for field_name in NormalizedChargeRecord.model_fields:
            lv, rv = getattr(lrec, field_name), getattr(rrec, field_name)
            if field_name == "amount":
                lv, rv = str(lv), str(rv)
            assert lv == rv, f"{charge_no}.{field_name}: {lv!r} != {rv!r}"
