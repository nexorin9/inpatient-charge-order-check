"""硬检规则执行器：按 registry 顺序执行规则，单条失败不中断同批。

执行顺序按规则注册序；缺输入规则静默拒绝（输出 0 条并记待确认），不猜。
同费用行多规则归并为一条（保留全部依据条款号），不重复计数。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..binding.resolver import BindReport
from ..models.charge import NormalizedChargeRecord
from ..models.finding import Finding
from . import existence_checks, numeric_checks
from .registry import RULES, RuleSpec
from .severity import missing_inputs_for

AVAILABLE_DEFAULTS = frozenset({"catalog_version", "guide_price"})


@dataclass
class EngineReport:
    """一次硬检执行的产出。"""

    findings: list[Finding] = field(default_factory=list)
    declined: dict[str, tuple[str, ...]] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def finding_count(self) -> int:
        return len(self.findings)


def run_engine(
    records: list[NormalizedChargeRecord],
    *,
    available_inputs: frozenset[str] = AVAILABLE_DEFAULTS,
    freq_limits: dict[str, int] | None = None,
    binding: BindReport | None = None,
) -> EngineReport:
    """执行硬检规则集。

    Args:
        records: 费用行。
        available_inputs: 当前可用输入键集合（缺则对应规则静默拒绝）。
        freq_limits: 频次上限字典（R7）。
        binding: 实体绑定报告（歧义行不产出差异结论）。
    """
    report = EngineReport()
    ambiguous = {r.charge_no for r in binding.results if r.ambiguous} if binding else set()
    eligible = [r for r in records if r.charge_no not in ambiguous]

    for rule in RULES:
        missing = missing_inputs_for(rule.id, available_inputs)
        if missing:
            report.declined[rule.id] = missing
            continue
        try:
            found = _run_rule(rule, eligible, freq_limits)
        except Exception as exc:  # 单条规则失败不中断同批
            report.errors.append(f"{rule.id}: {type(exc).__name__}: {exc}")
            continue
        report.findings.extend(found)

    report.findings = merge_findings(report.findings)
    return report


def _run_rule(rule: RuleSpec, records: list[NormalizedChargeRecord], freq_limits) -> list[Finding]:
    rid = rule.id
    out: list[Finding] = []
    if rid == "R1":
        out = numeric_checks.check_r1_daily_days(records)
    elif rid == "R5":
        out = [f for r in records if (f := numeric_checks.check_r5_date_window(r))]
    elif rid == "R6":
        out = [f for r in records if (f := numeric_checks.check_r6_catalog(r))]
    elif rid == "R7":
        out = numeric_checks.check_r7_frequency(records, freq_limits)
    elif rid == "R8":
        out = [f for r in records if (f := numeric_checks.check_r8_guide_price(r))]
    elif rid == "R9":
        out = [f for r in records if (f := existence_checks.check_r9_unapproved_order(r))]
    elif rid == "R10":
        out = [f for r in records if (f := existence_checks.check_r10_drug_without_order(r))]
    elif rid == "R11":
        out = [f for r in records if (f := existence_checks.check_r11_existence(r))]
    elif rid == "R4":
        out = [f for r in records if (f := existence_checks.check_r4_fabricated(r))]
    # R2 / R3 缺内涵字典，未进 available_inputs 时已在上面静默拒绝
    return out


def merge_findings(findings: list[Finding]) -> list[Finding]:
    """同费用行多规则归并为一条：保留全部依据条款号，不重复计数。

    严重度取最高（ERROR > WARNING），建议处置保留首条（人工仍可改判）。
    """
    merged: dict[str, Finding] = {}
    for finding in findings:
        key = finding.charge_no
        if key not in merged:
            merged[key] = finding.model_copy(deep=True)
            continue
        existing = merged[key]
        if finding.basis_ref not in existing.basis_ref:
            existing.basis_ref += "；" + finding.basis_ref
        if finding.label not in existing.label:
            existing.label += " + " + finding.label
        if finding.severity.value == "error":
            existing.severity = finding.severity
        if finding.reason not in existing.reason:
            existing.reason += "；" + finding.reason
    return list(merged.values())
