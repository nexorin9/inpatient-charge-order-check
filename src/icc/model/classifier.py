"""语义归类器：把自然语言医嘱名称 / 执行记录 / 医师说明归到 7 类固定标签。

标签集取值封闭（与 spec §6 一致）：停嘱未停费 / 套餐内含项目重复收费 /
执行与开立时间倒挂 / 漏记执行 / 正常不予处理 / 待补材料 / unclassified。
越界标签直接拒绝并记 model_error，不落进 unclassified 之外的兜底值。
上下文组装只带实体键与必要字段，不带姓名 / 身份证 / 住院号明文。
归类结论必须带 ≥1 个 evidence_refs（依据条目 + 源行号），缺证据落 pending_human。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..models.enums import SEMANTIC_LABEL_VALUES, SemanticLabel
from .errors import ModelError
from .gateway import ModelGateway
from .prompts import build_messages
from .schema import ModelVerdict, verdict_schema

FORBIDDEN_CONTEXT_KEYS = {"姓名", "身份证", "住院号", "patient_name", "id_card", "name"}


@dataclass
class ClassificationResult:
    """一条归类结果。"""

    label: str
    severity: str
    evidence_refs: list[str] = field(default_factory=list)
    reason: str = ""
    pending_human: bool = False
    model_error: str = ""


def assemble_context(record) -> dict[str, str]:
    """只带实体键 + 必要字段（住院流水号 / 费用行号 / 项目名 / 时刻 / 结算期间）。"""
    return {
        "encounter_no": record.encounter_no,
        "charge_no": record.charge_no,
        "item_name": record.item_name,
        "item_code": record.item_code,
        "order_start": str(record.order_start or "—"),
        "execution_time": str(record.execution_time or "—"),
        "charge_time": str(record.charge_time),
        "settlement_period": record.settlement_period,
    }


def classify(
    record,
    gateway: ModelGateway,
    *,
    basis_ref: str = "",
) -> ClassificationResult:
    """语义归类：经网关拿结构化结论，校验标签封闭与证据绑定。"""
    context = assemble_context(record)
    messages = build_messages(context)
    try:
        verdict = gateway.complete_json(verdict_schema(), messages)
    except ModelError as exc:
        # 模型不可达 / 4xx 配置错 / schema 校验失败一律降级到人工，
        # 不猜标签、不推进状态——业务层永不因模型故障自动放行。
        return ClassificationResult(
            label=SemanticLabel.unclassified.value,
            severity="warning",
            pending_human=True,
            model_error=f"模型调用失败落人工：{exc}",
        )

    if verdict.verdict_label not in SEMANTIC_LABEL_VALUES:
        return ClassificationResult(
            label=SemanticLabel.unclassified.value, severity="warning",
            pending_human=True, model_error=f"越界标签被拒：{verdict.verdict_label}",
        )
    if not verdict.evidence_refs:
        return ClassificationResult(
            label=verdict.verdict_label, severity=verdict.severity,
            pending_human=True, reason=verdict.reason, model_error="缺证据引用落 pending_human",
        )
    refs = list(verdict.evidence_refs)
    if basis_ref:
        refs.append(basis_ref)
    return ClassificationResult(
        label=verdict.verdict_label, severity=verdict.severity,
        evidence_refs=refs, reason=verdict.reason,
    )
