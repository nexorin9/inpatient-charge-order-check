"""人工改判边界：模型输出永不写回、永不推进状态；人工改判优先且留痕。

改判只能由 UI 确认路径触发，且必须给出非空原因；原因进审计链，可按批次导出。
写回请求体只接受 confirm() 之后的状态——模型 verdict 无路径直接进入写回请求体。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from ..models.enums import ItemState, Severity
from ..models.finding import Finding


@dataclass(frozen=True)
class OverrideRecord:
    """一条改判记录（进审计链）。"""

    charge_no: str
    operator_code: str
    reason: str
    before_label: str
    after_label: str
    before_severity: str
    after_severity: str
    timestamp: str


class OverrideError(ValueError):
    """改判不合法（缺原因 / 非确认路径）。"""


@dataclass
class OverrideLog:
    """改判日志（追加式）。"""

    records: list[OverrideRecord] = field(default_factory=list)

    def apply(
        self,
        finding: Finding,
        *,
        new_label: str,
        new_severity: Severity,
        operator_code: str,
        reason: str,
        confirmation_path: bool,
    ) -> Finding:
        """人工改判：覆盖模型结论并标记 human_override；缺原因 / 非确认路径被拒。"""
        if not confirmation_path:
            raise OverrideError("改判只能由 UI 确认路径触发")
        if not reason or not reason.strip():
            raise OverrideError("改判必须给出非空原因")
        record = OverrideRecord(
            charge_no=finding.charge_no,
            operator_code=operator_code,
            reason=reason,
            before_label=finding.label,
            after_label=new_label,
            before_severity=finding.severity.value,
            after_severity=new_severity.value,
            timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        self.records.append(record)
        updated = finding.model_copy(deep=True)
        updated.label = new_label
        updated.severity = new_severity
        return updated

    def export(self) -> list[dict]:
        """按批次导出（列序固定）。"""
        from dataclasses import asdict
        return [asdict(r) for r in self.records]


def build_writeback_body(finding: Finding) -> dict:
    """写回请求体只接受 confirm() 之后的状态（已确认 / 已提交）。

    模型输出路径调用本函数时 finding.state 仍是 待核查/已归因 → 显式拒绝。
    """
    if finding.state not in (ItemState.待确认, ItemState.已提交):
        raise OverrideError(
            f"条目状态 {finding.state.value} 未经 confirm()，不得进入写回请求体"
        )
    return {
        "encounter_no": finding.encounter_no,
        "charge_no": finding.charge_no,
        "action": finding.suggested_action.value,
        "reason_code": finding.label,
        "evidence_refs": [finding.basis_ref],
    }
