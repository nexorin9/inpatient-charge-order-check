"""取数失败路径的统一处理：不静默改数据、单条失败不中断同批。

EMPTY_BATCH 语义：当日未出账 → 0 条费用明细，批次不产出「无差异」结论；
单条失败 → 进「待补」并计数，其余条目照常产出。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .errors import ChargeAdapterError, ErrorCode

#: 批次摘要中「待补」条目。
@dataclass
class DeferredItem:
    charge_no: str
    reason: str
    error_code: str


@dataclass
class FetchOutcome:
    """取数结果 + 待补清单 + 批次摘要（失败不静默丢弃）。"""

    records: list = field(default_factory=list)
    deferred: list[DeferredItem] = field(default_factory=list)
    hard_error: ChargeAdapterError | None = None

    @property
    def summary(self) -> str:
        parts = [
            f"已对齐 {len(self.records)} 条",
            f"待补 {len(self.deferred)} 条",
        ]
        if self.hard_error:
            parts.append(f"批次失败：{self.hard_error.code}（{self.hard_error.headline}）")
        return " · ".join(parts)

    def assert_not_silent(self) -> None:
        """断言：任何失败都体现在 deferred 或 hard_error，未被静默吞掉。"""
        for item in self.deferred:
            assert item.reason and item.error_code, "待补条目必须带原因与错误码"
        if not self.records and not self.deferred and self.hard_error is None:
            raise ChargeAdapterError(
                code=ErrorCode.EMPTY_BATCH,
                detail="空批次既无记录、无待补、也无错误——不得当作「无差异」",
            )


def empty_batch_detail(period: str) -> ChargeAdapterError:
    """当日未出账的显式错误（不当作「无差异」）。"""
    return ChargeAdapterError(
        code=ErrorCode.EMPTY_BATCH,
        source=period,
        detail="结算期间无费用明细；本批次不产出「无差异」结论，请确认是否已出账",
    )
