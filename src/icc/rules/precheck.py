"""分级预检器：按严重度汇总，返回可提交集合 / 阻断集合及逐条阻断原因。

ERROR 级未确认 → 提交按钮禁用（按钮态，非弹窗）；WARNING 放行；
豁免必须显式列错误码（引自 registry.exempted_codes）并记入审计链。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..models.enums import ItemState, Severity
from ..models.finding import Finding
from .registry import exempted_codes
from .severity import is_blocking

VALID_EXEMPTIONS = frozenset(exempted_codes())


@dataclass
class PrecheckResult:
    """预检结果。"""

    submittable: list[Finding] = field(default_factory=list)
    blocked: list[Finding] = field(default_factory=list)
    block_reasons: dict[str, str] = field(default_factory=dict)
    exempted: dict[str, str] = field(default_factory=dict)

    @property
    def summary(self) -> str:
        return (
            f"可提交 {len(self.submittable)} 条 · 阻断 {len(self.blocked)} 条 · "
            f"已豁免 {len(self.exempted)} 条"
        )


def precheck(
    findings: list[Finding],
    exemptions: dict[str, str] | None = None,
) -> PrecheckResult:
    """按严重度汇总可提交/阻断集合。

    Args:
        findings: 差异条目。
        exemptions: 费用行号 → 豁免错误码（必须来自 VALID_EXEMPTIONS）。
    """
    exemptions = exemptions or {}
    invalid = {k: v for k, v in exemptions.items() if v not in VALID_EXEMPTIONS}
    if invalid:
        raise ValueError(f"豁免错误码必须是已登记码：{invalid}（可用：{sorted(VALID_EXEMPTIONS)}）")

    result = PrecheckResult()
    for finding in findings:
        if is_blocking(finding.severity) and finding.state != ItemState.已提交:
            code = exemptions.get(finding.charge_no)
            if code:
                result.exempted[finding.charge_no] = code
                result.submittable.append(finding)
                continue
            result.blocked.append(finding)
            result.block_reasons[finding.charge_no] = (
                f"{finding.severity.value.upper()} 级差异未确认未豁免：{finding.label}"
            )
        else:
            result.submittable.append(finding)
    return result
