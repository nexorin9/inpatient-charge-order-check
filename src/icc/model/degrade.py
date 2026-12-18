"""模型不可达降级：断网 / 超时 / schema 失败三条路径统一降级入口。

语义类条目一律 pending_human，不进可提交集合；状态不被误推进。
批次摘要必须打出五项计数，不得静默丢弃任何条目。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..models.finding import Finding


@dataclass
class DegradeReport:
    """降级后的条目分流与摘要计数。"""

    aligned: int = 0
    differences: int = 0
    hard_hits: int = 0
    pending_human: list[Finding] = field(default_factory=list)
    model_failures: int = 0
    hard_findings: list[Finding] = field(default_factory=list)

    @property
    def submittable(self) -> list[Finding]:
        """降级期间只有确定性硬检命中可进可提交集合（ ERROR 仍需确认）。"""
        return list(self.hard_findings)

    @property
    def summary(self) -> str:
        return (
            f"已对齐 {self.aligned} 条 / 差异 {self.differences} 条 / "
            f"硬检命中 {self.hard_hits} 条 / 待人工判读 {len(self.pending_human)} 条 / "
            f"模型调用失败 {self.model_failures} 次"
        )


def degrade(
    hard_findings: list[Finding],
    semantic_records: list[object],
    *,
    model_failures: int = 0,
    aligned: int = 0,
    differences: int = 0,
) -> DegradeReport:
    """不可达时：硬检命中保留，语义条目落 pending_human，不推进状态。"""
    report = DegradeReport(
        aligned=aligned,
        differences=differences or len(hard_findings),
        hard_hits=len(hard_findings),
        model_failures=model_failures,
        hard_findings=list(hard_findings),
    )
    from ..models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction

    for record in semantic_records:
        pending = Finding(
            charge_no=getattr(record, "charge_no", "UNKNOWN"),
            encounter_no=getattr(record, "encounter_no", "UNKNOWN"),
            basis_ref="—（待人工补依据）",
            item_name=getattr(record, "item_name", "—"),
            amount="0.00",
            label="待补材料",
            severity=Severity.WARNING,
            suggested_action=SuggestedAction.SUPPLEMENT,
            responsible_role=ResponsibleRole.收费处经办,
            state=ItemState.待核查,  # 不被误推进
        )
        report.pending_human.append(pending)
    return report
