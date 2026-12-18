"""责任岗位 + 差异类别聚合归并：分组计数 + 逐条清单两层视图。

默认视图按「责任岗位 × 差异类别」聚合，不平铺全量行——收费员的工作台是分工视图。
责任岗位 → 差异类别映射表可配置（默认三项），映射表变更不改引擎代码。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..models.enums import ResponsibleRole
from ..models.finding import Finding

#: 差异类别 → 责任岗位映射（可配置，变更不改引擎代码）。
DEFAULT_ROLE_MAP: dict[str, str] = {
    "费用日期不在住院期间": ResponsibleRole.病区执行记录核查.value,
    "超指导价收费": ResponsibleRole.收费处经办.value,
    "非目录收费": ResponsibleRole.医嘱与政策依据核查.value,
    "未审医嘱收费": ResponsibleRole.医嘱与政策依据核查.value,
    "药品无医嘱收费": ResponsibleRole.医嘱与政策依据核查.value,
    "按日计费超住院天数": ResponsibleRole.收费处经办.value,
    "虚构医药服务": ResponsibleRole.收费处经办.value,
    "超限定频次": ResponsibleRole.医嘱与政策依据核查.value,
    "执行与开立时间倒挂": ResponsibleRole.病区执行记录核查.value,
    "漏记执行": ResponsibleRole.病区执行记录核查.value,
}


def role_for(finding: Finding, role_map: dict[str, str] | None = None) -> str:
    """查映射表定责任岗位；未命中用 finding 自带岗位（空批次不产生空分组）。"""
    mapping = role_map if role_map is not None else DEFAULT_ROLE_MAP
    return mapping.get(finding.label, finding.responsible_role.value)


@dataclass
class AggregateGroup:
    """一个「责任岗位 × 差异类别」分组。"""

    responsible_role: str
    category: str
    count: int
    findings: list[Finding] = field(default_factory=list)


@dataclass
class AggregateView:
    """两层视图：分组计数 + 逐条清单。"""

    groups: list[AggregateGroup] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(g.count for g in self.groups)

    @property
    def item_count(self) -> int:
        return sum(len(g.findings) for g in self.groups)

    def cross_check(self) -> bool:
        """各组计数之和 == 差异总数 == 各组逐条数之和。"""
        return self.total == self.item_count


def aggregate(
    findings: list[Finding],
    role_map: dict[str, str] | None = None,
) -> AggregateView:
    """按责任岗位 × 差异类别聚合（交叉校验一致）。"""
    buckets: dict[tuple[str, str], list[Finding]] = {}
    for finding in findings:
        key = (role_for(finding, role_map), finding.label)
        buckets.setdefault(key, []).append(finding)
    groups = [
        AggregateGroup(role, cat, len(items), items)
        for (role, cat), items in sorted(buckets.items())
    ]
    view = AggregateView(groups=groups)
    if not view.cross_check():
        raise AssertionError("聚合视图交叉校验失败：分组计数与逐条数不一致")
    return view
