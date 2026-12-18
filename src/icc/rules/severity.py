"""严重度分级与静默拒绝语义。

ERROR 级未确认 → 提交按钮禁用；WARNING 放行。
「缺输入则该规则不产出」= 输出 0 条并记待确认，不猜、不降级为启发式。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..models.enums import Severity

#: 缺输入时被静默拒绝的规则及其所需输入键。
RULE_INPUT_REQUIREMENTS: dict[str, tuple[str, ...]] = {
    "R2": ("price_item_connotation_dict",),
    "R3": ("price_item_connotation_dict",),
    "R6": ("catalog_version",),
    "R7": ("frequency_cap_dict",),
    "R8": ("guide_price",),
}


@dataclass
class RuleOutcome:
    """一条规则的执行结果：命中条目 + 是否因缺输入被静默拒绝。"""

    rule_id: str
    findings: list = field(default_factory=list)
    declined_for_missing: tuple[str, ...] = ()

    @property
    def is_decided(self) -> bool:
        return not self.declined_for_missing


def missing_inputs_for(rule_id: str, available: frozenset[str]) -> tuple[str, ...]:
    """给定可用输入键集合，返回某规则缺少的输入键（缺则静默拒绝）。"""
    required = RULE_INPUT_REQUIREMENTS.get(rule_id, ())
    return tuple(key for key in required if key not in available)


def is_blocking(severity: Severity | str) -> bool:
    """ERROR 级阻断提交；WARNING 放行。"""
    value = severity.value if isinstance(severity, Severity) else severity
    return value == Severity.ERROR.value
