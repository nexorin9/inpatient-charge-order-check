"""回执错误码状态机：HIS 侧错误码各有处置路径，不一刀切当成功或失败。

E_DUPLICATE            → 视为成功，复用首次回执号
E_INVALID_STATE        → 条目退回待核查
E_AMOUNT_MISMATCH      → 标记需人工复核并阻断该条（已挂起）
未识别错误码           → 保守落 pending_writeback，记原始响应，不猜成功、不丢弃
"""

from __future__ import annotations

from dataclasses import dataclass

from ..models.enums import ItemState
from ..models.state_machine import mark_pending_review, mark_receipted, mark_returned

E_DUPLICATE = "E_DUPLICATE"
E_INVALID_STATE = "E_INVALID_STATE"
E_AMOUNT_MISMATCH = "E_AMOUNT_MISMATCH"

OUTCOME_SUCCESS = "receipt_success"
OUTCOME_RETURNED = "returned"
OUTCOME_REVIEW = "needs_human_review"
OUTCOME_PENDING = "pending_writeback"

#: 批次摘要四类计数。
SUMMARY_KEYS = (OUTCOME_SUCCESS, OUTCOME_RETURNED, OUTCOME_REVIEW, OUTCOME_PENDING)


@dataclass(frozen=True)
class ReceiptDecision:
    outcome: str
    next_state: ItemState | None
    message: str
    receipt_no: str = ""


def _error_code(raw: dict) -> str:
    for key in ("error_code", "code"):
        value = raw.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def decide(raw: dict) -> ReceiptDecision:
    """按回执响应决定条目去向。raw = {receipt_no, accepted, message, error_code?}。"""
    code = _error_code(raw)
    receipt_no = str(raw.get("receipt_no") or "")
    accepted = bool(raw.get("accepted"))

    if accepted and receipt_no:
        return ReceiptDecision(OUTCOME_SUCCESS, ItemState.已回执, "回执成功", receipt_no)
    if code == E_DUPLICATE:
        return ReceiptDecision(OUTCOME_SUCCESS, ItemState.已回执, "重复提交，复用首次回执", receipt_no)
    if code == E_INVALID_STATE:
        return ReceiptDecision(OUTCOME_RETURNED, ItemState.待核查, "HIS 侧状态不符，退回待核查")
    if code == E_AMOUNT_MISMATCH:
        return ReceiptDecision(
            OUTCOME_REVIEW,
            ItemState.已挂起,
            "金额与 HIS 不一致，已挂起待人工复核",
        )
    return ReceiptDecision(
        OUTCOME_PENDING,
        None,
        f"未识别回执码「{code or '空'}」，保守落 pending_writeback",
        receipt_no,
    )


def apply_decision(finding, decision: ReceiptDecision):
    """按处置决定推进条目；pending_writeback 不改业务状态。"""
    if decision.next_state is None:
        return finding
    target = decision.next_state
    if target is ItemState.已回执:
        return mark_receipted(finding, receipt_no=decision.receipt_no)
    if target is ItemState.待核查:
        # 已提交 → 已退回（旁路）→ 待核查，全程走显式合法跃迁
        returned = mark_returned(finding)
        return mark_pending_review(returned)
    updated = finding.model_copy(deep=True)
    updated.state = target
    return updated
