"""T34 责任岗位 × 差异类别聚合验收：分组计数与逐条一致、映射可配置、空批次无空分组。"""

from __future__ import annotations

from icc.models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from icc.models.finding import Finding
from icc.rules.merge import DEFAULT_ROLE_MAP, aggregate, role_for


def _finding(charge_no="ZD1", label="费用日期不在住院期间"):
    return Finding(
        charge_no=charge_no, encounter_no="IP1", basis_ref="R5@L1", item_name="项目",
        amount="20.00", label=label, severity=Severity.ERROR,
        suggested_action=SuggestedAction.EXPLAIN,
        responsible_role=ResponsibleRole.收费处经办, state=ItemState.待核查,
    )


def test_group_count_equals_item_count() -> None:
    view = aggregate([
        _finding("ZD1"), _finding("ZD2"),
        _finding("ZD3", "超指导价收费"),
    ])
    assert view.total == 3 and view.item_count == 3
    assert view.cross_check()
    assert sum(len(g.findings) for g in view.groups) == 3


def test_role_map_configurable() -> None:
    custom = {**DEFAULT_ROLE_MAP, "超指导价收费": ResponsibleRole.病区执行记录核查.value}
    assert role_for(_finding(label="超指导价收费"), custom) == ResponsibleRole.病区执行记录核查.value


def test_empty_batch_no_empty_groups() -> None:
    assert aggregate([]).groups == []


def test_two_level_view_groups_by_role_and_category() -> None:
    view = aggregate([_finding("ZD1"), _finding("ZD2"), _finding("ZD3", "超指导价收费")])
    pairs = {(g.responsible_role, g.category) for g in view.groups}
    # 类别 → 责任岗位映射取自 DEFAULT_ROLE_MAP（费用日期越界归病区执行记录核查）
    assert (DEFAULT_ROLE_MAP["费用日期不在住院期间"], "费用日期不在住院期间") in pairs
    assert len(pairs) >= 2
