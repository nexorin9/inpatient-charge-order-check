"""提示模板外置为文件（模板 + 标签集 + 输出 schema 描述），便于审计 prompt_hash。

模板不含患者可识别明细：只放实体键占位符（住院流水号 / 费用行号 / 项目名 / 时刻），
不放姓名 / 身份证 / 住院号明文。
"""

from __future__ import annotations

from pathlib import Path

from ..models.enums import SEMANTIC_LABEL_VALUES

PROMPTS_DIR = Path(__file__).resolve().parents[3] / "src" / "icc" / "model" / "prompt_files"
SYSTEM_PROMPT = (
    "你是住院收费处的对账说明协办。只依据给定的费用与医嘱/执行记录字段，"
    "把差异归到固定标签之一。不得输出诊断或治疗建议，不得编造依据条款。"
    "标签集：{labels}。输出 JSON，含 verdict_label / severity / evidence_refs / reason / confidence。"
).format(labels="、".join(sorted(SEMANTIC_LABEL_VALUES)))

USER_TEMPLATE = (
    "结算期间：{settlement_period}\n"
    "住院流水号：{encounter_no}\n费用行号：{charge_no}\n"
    "项目：{item_name}（{item_code}）\n"
    "医嘱开立时间：{order_start}\n执行时间：{execution_time}\n收费时间：{charge_time}\n"
    "已知字段：{class_hint}\n"
    "请归类并给出至少一条 evidence_refs。"
)


def build_messages(class_hint: dict[str, str]) -> list[dict[str, str]]:
    """组装 OpenAI-compatible messages。只带实体键与必要字段，不带患者明细。"""
    forbidden = {"姓名", "身份证", "住院号", "patient_name", "id_card"}
    safe_hint = {k: v for k, v in class_hint.items() if k not in forbidden}
    user = USER_TEMPLATE.format(
        settlement_period=safe_hint.get("settlement_period", "—"),
        encounter_no=safe_hint.get("encounter_no", "—"),
        charge_no=safe_hint.get("charge_no", "—"),
        item_name=safe_hint.get("item_name", "—"),
        item_code=safe_hint.get("item_code", "—"),
        order_start=safe_hint.get("order_start", "—"),
        execution_time=safe_hint.get("execution_time", "—"),
        charge_time=safe_hint.get("charge_time", "—"),
        class_hint="；".join(f"{k}={v}" for k, v in safe_hint.items()),
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
