"""数值与日期类规则判定：R1 / R5 / R6 / R7 / R8。

判定内核与规则登记（registry）解耦：改规则不动评测口径。
边界纪律：跨月结算期间不影响判定（判的是住院日期区间）；出账宽限窗口给 1 天；
缺输入（指南价 / 目录版本 / 频次字典）→ 该规则不产出，记待确认，不猜。
金额一律 Decimal 比较，不做 float 转换。
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from ..models.charge import NormalizedChargeRecord
from ..models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from ..models.finding import Finding
from .basis import R5_BASIS
from .registry import RULES_BY_ID

BILLING_GRACE_DAYS = 1

#: 规则类别 → 责任岗位映射（可配置，默认三项）。
CATEGORY_ROLE = {
    "R1": ResponsibleRole.收费处经办,
    "R5": ResponsibleRole.病区执行记录核查,
    "R6": ResponsibleRole.医嘱与政策依据核查,
    "R7": ResponsibleRole.医嘱与政策依据核查,
    "R8": ResponsibleRole.收费处经办,
}


def _finding(
    record: NormalizedChargeRecord,
    rule_id: str,
    category: str,
    reason: str,
    severity: Severity = Severity.ERROR,
    action: SuggestedAction = SuggestedAction.EXPLAIN,
) -> Finding:
    rule = RULES_BY_ID[rule_id]
    return Finding(
        charge_no=record.charge_no,
        encounter_no=record.encounter_no,
        order_no=record.order_no,
        execution_no=record.execution_no,
        basis_ref=rule.basis.basis_ref,
        item_name=record.item_name,
        amount=f"{record.amount:.2f}",
        label=category,
        severity=severity,
        suggested_action=action,
        responsible_role=CATEGORY_ROLE[rule_id],
        state=ItemState.已归因,
        reason=reason,
        rule_id=rule_id,
    )


def check_r5_date_window(record, grace_days: int = BILLING_GRACE_DAYS) -> Finding | None:
    """R5：费用发生日期是否落在住院日期区间内（含出账宽限窗口）。"""
    upper = record.dischtime + timedelta(days=grace_days)
    if record.admittime <= record.charge_time <= upper:
        return None
    if record.charge_time > upper:
        reason = (
            f"费用发生时间 {record.charge_time:%Y-%m-%d %H:%M} 晚于出院时间 "
            f"{record.dischtime:%Y-%m-%d %H:%M} 加 {grace_days} 天出账宽限窗口（{upper:%Y-%m-%d %H:%M}）。"
        )
    else:
        reason = (
            f"费用发生时间 {record.charge_time:%Y-%m-%d %H:%M} 早于入院时间 "
            f"{record.admittime:%Y-%m-%d %H:%M}，费用日期不在住院期间。"
        )
    return _finding(record, "R5", "费用日期不在住院期间", reason)


def check_r8_guide_price(record) -> Finding | None:
    """R8：收费金额 > 政府最高指导价（Decimal 比较，缺指导价不产出）。"""
    if record.guide_price is None:
        return None
    if record.amount <= record.guide_price:
        return None
    reason = (
        f"收费金额 {record.amount:.2f} 高于政府最高指导价 {record.guide_price:.2f}，"
        f"差额 {(record.amount - record.guide_price):.2f}。"
    )
    return _finding(record, "R8", "超指导价收费", reason, action=SuggestedAction.REFUND)


def check_r6_catalog(record, catalog_available: bool = True) -> Finding | None:
    """R6：非目录 / 超目录限定支付范围。缺目录版本时不产出。"""
    if not catalog_available:
        return None
    if record.is_in_catalog:
        return None
    # 自费项目按自费结算不算违规（口径冲突保护）
    if record.class_code in ("自费", "自费项目"):
        return None
    reason = f"项目 {record.item_code}（{record.item_name}）不在医保三大目录内，却纳入医保结算。"
    return _finding(record, "R6", "非目录收费", reason, action=SuggestedAction.EXPLAIN)


def check_r7_frequency(
    records: list[NormalizedChargeRecord],
    freq_limits: dict[str, int] | None = None,
) -> list[Finding]:
    """R7：限定频次超规（同一项目在时间窗内计数 > 上限）。缺字典不产出。"""
    if not freq_limits:
        return []
    findings: list[Finding] = []
    from collections import defaultdict
    counts: dict[tuple[str, str], int] = defaultdict(int)
    first: dict[tuple[str, str], NormalizedChargeRecord] = {}
    for record in records:
        key = (record.encounter_no, record.item_code)
        counts[key] += 1
        first.setdefault(key, record)
    for (encounter, item_code), count in counts.items():
        limit = freq_limits.get(item_code)
        if limit is None or count <= limit:
            continue
        record = first[(encounter, item_code)]
        reason = f"项目 {item_code} 在本次住院期间计费 {count} 次，超过限定频次 {limit} 次。"
        findings.append(
            _finding(record, "R7", "超限定频次", reason, severity=Severity.WARNING)
        )
    return findings


def check_r1_daily_days(records: list[NormalizedChargeRecord]) -> list[Finding]:
    """R1：按日计费项目的计费天数 > 实际住院天数。"""
    from collections import defaultdict
    groups: dict[str, list[NormalizedChargeRecord]] = defaultdict(list)
    for record in records:
        if record.daily_flag:
            groups[record.encounter_no].append(record)
    findings: list[Finding] = []
    for encounter, group in groups.items():
        sample = group[0]
        stay_days = max(1, (sample.dischtime.date() - sample.admittime.date()).days)
        charged_days = len({r.charge_time.date() for r in group})
        if charged_days <= stay_days:
            continue
        reason = (
            f"按日计费项目计费 {charged_days} 天，超过实际住院 {stay_days} 天，属超标准收费。"
        )
        findings.append(
            _finding(sample, "R1", "按日计费超住院天数", reason, action=SuggestedAction.REFUND)
        )
    return findings
