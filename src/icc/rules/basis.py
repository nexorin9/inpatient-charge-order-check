"""规则依据锚点。

每条规则都必须带「依据（文件 + 文号 + 条款）+ 判定算子 + 可判定性」。
没有官方口径的输入不得混进硬规则——一律标「经验推断」并进待确认清单。

依据原文一律从 ``domain/`` 检索得到，**不凭印象写条款**。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RuleBasis:
    """一条规则的依据锚点。"""

    rule_id: str
    name: str
    source_file: str
    doc_no: str
    clause: str
    quote: str
    operator: str
    decidability: str
    severity: str
    case_refs: tuple[str, ...] = ()

    @property
    def basis_ref(self) -> str:
        """写进差异清单的「依据条款号」。"""
        return f"{self.source_file.split('/')[-1]}{self.clause}"


#: R5 —— 费用发生日期超出住院日期范围。
#: 依据：domain/rules/医保违规负面清单.md §4 智能审核规则第 6 条（原文照抄）；
#: 案例：domain/cases/settlement_qc_cases.json#qc-004（〔2019〕55号，official）。
R5_BASIS = RuleBasis(
    rule_id="R5",
    name="费用发生日期超出住院日期范围",
    source_file="domain/rules/医保违规负面清单.md",
    doc_no="—",
    clause="§4 智能审核规则第 6 条",
    quote=(
        "6. **费用日期不在住院期间**：费用发生日期超出住院日期范围，"
        "或一次性补传费用明细；"
    ),
    operator="admittime <= charge_time <= dischtime + 出账宽限窗口",
    decidability="可判定",
    severity="error",
    case_refs=("domain/cases/settlement_qc_cases.json#qc-004（〔2019〕55号）",),
)
