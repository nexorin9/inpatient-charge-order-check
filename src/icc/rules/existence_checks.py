"""存在性类规则：R9 / R10 / R11 + R4 分层。

存在性一致是本轮核心判定；但「缺执行记录」不等于「未执行」，只能出 WARNING
提示人工核，**不定性为违规**。

R4 分层：charge ∧ 无匹配医嘱 ∧ 无匹配执行记录 → 强阳性（可判定）；
仅无医嘱而执行记录有 → 弱阳性，交模型判读层（硬检拒判）。
药品判定：class_code 命中药品分类时强制要求 order_no 存在。
"""

from __future__ import annotations

from ..models.charge import NormalizedChargeRecord
from ..models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from ..models.finding import Finding
from .registry import RULES_BY_ID

DRUG_CLASSES = {"甲", "乙", "药品"}  # 药品分类（真实系统由价表 class_code 区分）

CATEGORY_ROLE = {
    "R9": ResponsibleRole.医嘱与政策依据核查,
    "R10": ResponsibleRole.医嘱与政策依据核查,
    "R11": ResponsibleRole.病区执行记录核查,
    "R4": ResponsibleRole.收费处经办,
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


def check_r9_unapproved_order(record: NormalizedChargeRecord) -> Finding | None:
    """R9：未经审核通过的医嘱已产生费用。医嘱状态缺失不判（缺输入）。"""
    if not record.order_no or record.order_status is None:
        return None
    if record.order_status in ("已通过", "已审核", "审核通过"):
        return None
    reason = f"医嘱 {record.order_no} 状态为「{record.order_status}」，尚未审核通过却已产生费用。"
    return _finding(record, "R9", "未审医嘱收费", reason)


def check_r10_drug_without_order(record: NormalizedChargeRecord) -> Finding | None:
    """R10：药品费用无医嘱 → 强阳性；有执行记录但无医嘱 → 弱阳性不判（交模型）。"""
    if record.class_code not in DRUG_CLASSES:
        return None
    if record.order_no is not None:
        return None
    if record.execution_no is not None:
        return None  # 弱阳性，交模型语义层，硬检拒判
    reason = f"药品项目 {record.item_name}（{record.item_code}）无对应医嘱且无执行记录，属强阳性。"
    return _finding(record, "R10", "药品无医嘱收费", reason, action=SuggestedAction.STOP)


def check_r4_fabricated(record: NormalizedChargeRecord) -> Finding | None:
    """R4 强阳性：有费用、无医嘱、无执行记录。弱阳性不入硬检。"""
    if record.order_no is not None or record.execution_no is not None:
        return None
    reason = f"费用行 {record.charge_no} 无匹配医嘱且无执行记录，疑似虚构医药服务项目，需人工核实。"
    return _finding(record, "R4", "虚构医药服务", reason, action=SuggestedAction.EXPLAIN)


def check_r11_existence(record: NormalizedChargeRecord) -> Finding | None:
    """R11：存在性一致——缺执行记录只出 WARNING，不定性为「未执行」。

    执行记录号本身格式非法（无法解析回源行）才出 ERROR。
    """
    if record.execution_no and "INVALID" in record.execution_no.upper():
        reason = f"执行记录号 {record.execution_no} 无法解析回源行，证据链不完整。"
        return _finding(record, "R11", "执行记录锚点无效", reason, severity=Severity.ERROR)
    if record.execution_no is None and record.order_no is not None:
        # 缺执行记录 ≠ 未执行：只提示，不定性
        reason = f"费用行 {record.charge_no} 缺执行记录号，无法确认是否已执行，请人工核对（不代表未执行）。"
        return _finding(record, "R11", "缺执行记录待核", reason, severity=Severity.WARNING)
    return None
