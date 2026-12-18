"""状态与标签枚举（取值封闭）。

条目 7 态与批次 6 态构成双层状态机；严重度分 ERROR / WARNING 两级。
语义标签 7 类 + unclassified 用于模型语义归类，取值封闭——越界标签一律拒绝。
枚举值一旦发布不再变更——台账、审计与界面都按这些字符串落库。
"""

from __future__ import annotations

from enum import Enum


class ItemState(str, Enum):
    """单条目状态（7 态）。

    待核查 → 已归因 → 待确认 → 已提交 → 已回执；已退回 / 已挂起为旁路终态。
    """

    待核查 = "pending_review"
    已归因 = "attributed"
    待确认 = "pending_confirm"
    已提交 = "submitted"
    已回执 = "receipted"
    已退回 = "returned"
    已挂起 = "suspended"


class BatchState(str, Enum):
    """批次状态（6 态）：三种终结态 已完成 / 部分失败 / 已失败。"""

    已初始化 = "initialized"
    取数中 = "fetching"
    判定中 = "judging"
    待确认 = "pending_confirm"
    提交中 = "submitting"
    已完成 = "completed"
    部分失败 = "partial_failed"
    已失败 = "failed"


class Severity(str, Enum):
    """差异严重度。

    ERROR 级未确认 → 提交按钮禁用；WARNING 级放行。
    """

    ERROR = "error"
    WARNING = "warning"


class SuggestedAction(str, Enum):
    """建议处置（草稿，四选一）。

    只出草稿，不预填签名、生效时间与执行人；必须人工逐条确认后才可提交。
    """

    STOP = "stop"
    REFUND = "refund"
    SUPPLEMENT = "supplement"
    EXPLAIN = "explain"


class ResponsibleRole(str, Enum):
    """差异处理责任岗位（默认三项，映射表可配置）。"""

    收费处经办 = "billing_clerk"
    病区执行记录核查 = "ward_execution_check"
    医嘱与政策依据核查 = "order_and_basis_check"


class SemanticLabel(str, Enum):
    """模型语义归类标签（7 类固定 + unclassified），与 spec §6 一致。

    取值封闭：越界标签直接拒绝并记 model_error，不落进 unclassified 之外的兜底值。
    """

    停嘱未停费 = "stop_order_still_billed"
    套餐内含项目重复收费 = "package_duplicate_charge"
    执行与开立时间倒挂 = "execution_order_inversion"
    漏记执行 = "missing_execution_record"
    正常不予处理 = "no_action"
    待补材料 = "need_supplement"
    unclassified = "unclassified"


#: 模型层拒判标签（命中其一即视为拒判，不进可提交集合）。
REJECT_LABELS: frozenset[str] = frozenset(
    {
        SemanticLabel.unclassified.value,
        SemanticLabel.待补材料.value,
        "pending_human",
        "pending_writeback",
    }
)

#: 条目合法状态取值集合（封闭）。
ITEM_STATE_VALUES: frozenset[str] = frozenset(s.value for s in ItemState)
#: 批次合法状态取值集合（封闭）。
BATCH_STATE_VALUES: frozenset[str] = frozenset(s.value for s in BatchState)
#: 语义标签合法取值集合（封闭）。
SEMANTIC_LABEL_VALUES: frozenset[str] = frozenset(s.value for s in SemanticLabel)
