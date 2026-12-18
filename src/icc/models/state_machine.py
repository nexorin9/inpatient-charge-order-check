"""双层状态机：条目 7 态 × 批次 6 态。

合法跃迁表显式列出，非法跃迁抛 E_INVALID_STATE 并给出当前态与目标态。
唯一能进入「已提交」的路径：confirm(finding) → Confirmation → mark_submitted()。
模型输出路径拿不到 Confirmation，因此代码层无法推进条目状态。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from .enums import BatchState, ItemState
from .finding import Finding

E_INVALID_STATE = "E_INVALID_STATE"


class StateTransitionError(ValueError):
    """非法状态跃迁（E_INVALID_STATE）。"""

    def __init__(self, current: str, target: str, *, layer: str = "item") -> None:
        self.current = current
        self.target = target
        self.layer = layer
        super().__init__(
            f"[{E_INVALID_STATE}] {layer} 非法跃迁：{current} → {target}"
        )


#: 条目 7 态合法跃迁（已回执为终态；已挂起 / 已退回为可恢复的旁路态）。
#: 待核查 → 待确认 直连：硬检命中的条目由收费员逐条确认时直接定稿，
#: 不强制先走「已归因」——确认动作本身即完成归因落定。
ITEM_TRANSITIONS: dict[ItemState, frozenset[ItemState]] = {
    ItemState.待核查: frozenset({ItemState.已归因, ItemState.待确认, ItemState.已挂起}),
    ItemState.已归因: frozenset({ItemState.待确认, ItemState.已挂起}),
    ItemState.待确认: frozenset({ItemState.已提交, ItemState.已退回, ItemState.已挂起}),
    ItemState.已提交: frozenset({ItemState.已回执, ItemState.已退回, ItemState.已挂起}),
    ItemState.已回执: frozenset(),
    ItemState.已退回: frozenset({ItemState.待核查, ItemState.已挂起}),
    ItemState.已挂起: frozenset({ItemState.待核查}),
}

#: 批次 6 态合法跃迁（三种终结态：已完成 / 部分失败 / 已失败）。
BATCH_TRANSITIONS: dict[BatchState, frozenset[BatchState]] = {
    BatchState.已初始化: frozenset({BatchState.取数中, BatchState.已失败}),
    BatchState.取数中: frozenset({BatchState.判定中, BatchState.部分失败, BatchState.已失败}),
    BatchState.判定中: frozenset({BatchState.待确认, BatchState.部分失败, BatchState.已失败}),
    BatchState.待确认: frozenset({BatchState.提交中, BatchState.部分失败, BatchState.已失败}),
    BatchState.提交中: frozenset({BatchState.已完成, BatchState.部分失败, BatchState.已失败}),
    BatchState.已完成: frozenset(),
    BatchState.部分失败: frozenset(),
    BatchState.已失败: frozenset(),
}


def can_transition(current, target, *, layer: str = "item") -> bool:
    """判断跃迁是否合法。"""
    table = BATCH_TRANSITIONS if layer == "batch" else ITEM_TRANSITIONS
    return target in table.get(current, frozenset())


def transition(current, target, *, layer: str = "item"):
    """执行跃迁；非法时抛 E_INVALID_STATE。"""
    if not can_transition(current, target, layer=layer):
        raise StateTransitionError(current.value, target.value, layer=layer)
    return target


@dataclass(frozen=True)
class Confirmation:
    """人工逐条确认凭证：只有 confirm() 能构造。"""

    finding: Finding
    operator_code: str
    confirmed_at: str


def confirm(finding: Finding, *, operator_code: str) -> Confirmation:
    """收费员逐条确认：条目推进到「待确认」，并发放确认凭证。

    这是唯一能把条目送上写回路径的入口；模型判定路径无确认凭证。
    """
    if not operator_code or not operator_code.strip():
        raise ValueError("确认必须给出操作者代号")
    advanced = transition(finding.state, ItemState.待确认)
    updated = finding.model_copy(deep=True)
    updated.state = advanced
    return Confirmation(
        finding=updated,
        operator_code=operator_code,
        confirmed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


def mark_submitted(confirmation: Confirmation) -> Finding:
    """仅凭确认凭证把条目推进到「已提交」。不接受裸 Finding。"""
    if not isinstance(confirmation, Confirmation):
        raise TypeError("mark_submitted 只接受 confirm() 发放的 Confirmation")
    finding = confirmation.finding
    advanced = transition(finding.state, ItemState.已提交)
    updated = finding.model_copy(deep=True)
    updated.state = advanced
    return updated


def mark_receipted(finding: Finding, *, receipt_no: str) -> Finding:
    """以 HIS 回执号为准推进到「已回执」；无回执号不得调用。"""
    if not receipt_no:
        raise ValueError("无回执号不得置「已回执」")
    advanced = transition(finding.state, ItemState.已回执)
    updated = finding.model_copy(deep=True)
    updated.state = advanced
    return updated


def mark_returned(finding: Finding) -> Finding:
    """HIS 侧 E_INVALID_STATE → 已退回（旁路态）。"""
    advanced = transition(finding.state, ItemState.已退回)
    updated = finding.model_copy(deep=True)
    updated.state = advanced
    return updated


def mark_pending_review(finding: Finding) -> Finding:
    """已退回 / 已挂起 → 待核查（旁路恢复）。"""
    advanced = transition(finding.state, ItemState.待核查)
    updated = finding.model_copy(deep=True)
    updated.state = advanced
    return updated
