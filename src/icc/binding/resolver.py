"""实体绑定与歧义拒绝：跨源匹配走「住院流水号 + 项目编码 + 时间窗」。

一对一必须唯一；命中多条 → ambiguous 拒绝判定，**不取第一条也不取最近一条**。
缺 order_no 时不猜，落 ambiguous；费用行直带 order_no 与时间窗匹配两种适配都支持。
ambiguous 条目进批次摘要计数，不隐藏、不产出差异结论。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

from ..models.charge import NormalizedChargeRecord
from .keys import EntityKeys, normalize_key

TIME_WINDOW = timedelta(minutes=30)  # 时间窗匹配容差


@dataclass
class BindingResult:
    """一条费用行的绑定结果。"""

    charge_no: str
    order_no: str | None = None
    execution_no: str | None = None
    ambiguous: bool = False
    reason: str = ""


@dataclass
class BindReport:
    """批次绑定报告：结果 + ambiguous 计数（进批次摘要）。"""

    results: list[BindingResult] = field(default_factory=list)

    @property
    def ambiguous_count(self) -> int:
        return sum(1 for r in self.results if r.ambiguous)

    @property
    def summary(self) -> str:
        return f"已对齐 {len(self.results) - self.ambiguous_count} 条 · 歧义拒绝 {self.ambiguous_count} 条"


def resolve_bindings(
    charges: list[NormalizedChargeRecord],
    orders: list[dict] | None = None,
    executions: list[dict] | None = None,
) -> BindReport:
    """为每条费用行绑定医嘱号与执行记录号。

    Args:
        charges: 费用行（统一内部结构）。
        orders: 医嘱行（含 order_no / item_code / order_start / status）。
        executions: 执行记录行（含 execution_no / order_no / execution_time）。
    """
    orders = orders or []
    executions = executions or []
    order_index: dict[tuple[str, str], list[dict]] = {}
    for o in orders:
        key = (normalize_key(str(o.get("encounter_no", ""))), normalize_key(str(o.get("item_code", ""))))
        order_index.setdefault(key, []).append(o)

    exec_index: dict[str, list[dict]] = {}
    for e in executions:
        exec_index.setdefault(normalize_key(str(e.get("order_no", ""))), []).append(e)

    report = BindReport()
    for charge in charges:
        keys = EntityKeys.from_record(charge)
        result = BindingResult(charge_no=charge.charge_no)

        if keys.order_no:
            # 费用行直带 order_no：检查是否一对多歧义
            candidates = [
                o for o in orders
                if normalize_key(str(o.get("order_no", ""))) == keys.order_no
                and normalize_key(str(o.get("encounter_no", ""))) == keys.encounter_no
            ]
            if len(candidates) > 1:
                result.ambiguous = True
                result.reason = f"直带医嘱号 {keys.order_no} 命中 {len(candidates)} 条医嘱，歧义拒绝"
                report.results.append(result)
                continue
            result.order_no = keys.order_no
        else:
            # 时间窗匹配：住院流水号 + 项目编码 + 时间窗
            key = (keys.encounter_no, normalize_key(charge.item_code))
            candidates = order_index.get(key, [])
            if charge.order_start:
                windowed = [
                    o for o in candidates
                    if _within_window(o.get("order_start"), charge.order_start)
                ]
                candidates = windowed or candidates
            if len(candidates) != 1:
                result.ambiguous = True
                result.reason = (
                    f"缺医嘱号且时间窗匹配 {len(candidates)} 条医嘱，歧义拒绝"
                    if len(candidates) > 1
                    else "缺医嘱号且无唯一匹配医嘱，歧义拒绝"
                )
                report.results.append(result)
                continue
            result.order_no = str(candidates[0].get("order_no", "")) or None

        # 执行记录：按 order_no 匹配，一对多也歧义
        execs = exec_index.get(normalize_key(result.order_no or ""), [])
        if len(execs) > 1:
            result.ambiguous = True
            result.reason = f"医嘱 {result.order_no} 命中 {len(execs)} 条执行记录，歧义拒绝"
            report.results.append(result)
            continue
        if execs:
            result.execution_no = str(execs[0].get("execution_no", "")) or None

        report.results.append(result)
    return report


def _within_window(order_start: object, charge_start: object) -> bool:
    from datetime import datetime

    def parse(v: object) -> datetime | None:
        if isinstance(v, datetime):
            return v
        if isinstance(v, str):
            try:
                return datetime.fromisoformat(v)
            except ValueError:
                return None
        return None

    a, b = parse(order_start), parse(charge_start)
    if a is None or b is None:
        return False
    return abs((a - b).total_seconds()) <= TIME_WINDOW.total_seconds()
