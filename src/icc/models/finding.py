"""差异结论 Finding：四元证据锚点 + 标签 + 严重度 + 建议处置 + 状态。

四元证据锚点 = 费用行号 / 医嘱号 / 执行记录号 / 依据条款号。
每条结论都要能点回源行；缺锚点即不可提交（校验逻辑在证据链完整性任务落地）。

本模型**不落患者可识别明细**：只有住院流水号、费用行号、医嘱号、执行记录号与依据条款号。
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .enums import ItemState, ResponsibleRole, Severity, SuggestedAction


class Finding(BaseModel):
    """一条差异结论。"""

    model_config = ConfigDict(use_enum_values=False)

    charge_no: str = Field(description="费用行号（锚点 1/4）")
    encounter_no: str = Field(description="住院流水号")
    order_no: str | None = Field(default=None, description="医嘱号（锚点 2/4，可空但须显式标记缺失）")
    execution_no: str | None = Field(default=None, description="执行记录号（锚点 3/4，可空但须显式标记缺失）")
    basis_ref: str = Field(description="依据条款号（锚点 4/4）")
    item_name: str = Field(description="费用项目名称")
    amount: str = Field(description="金额（两位小数字符串，不做 float 累加）")
    label: str = Field(description="差异类别")
    severity: Severity = Field(description="严重度：error / warning")
    suggested_action: SuggestedAction = Field(description="建议处置（草稿，四选一）")
    responsible_role: ResponsibleRole = Field(description="责任岗位")
    state: ItemState = Field(default=ItemState.待核查, description="条目状态")
    reason: str = Field(default="", description="判定理由（可读）")
    source_file: str | None = Field(default=None, description="来源文件名（可回溯到源行）")
    source_line: int | None = Field(default=None, description="来源行号")
    rule_id: str | None = Field(default=None, description="命中的规则编号（R1–R11），供评测归一与审计")
