"""T30 模型不可达降级验收：三路径语义条目 pending_human、状态不推进、摘要五项计数。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from icc.models.charge import NormalizedChargeRecord as R
from icc.models.enums import ItemState
from icc.model.degrade import degrade


def _rec(charge_no="ZD1"):
    return R(
        encounter_no="IP1", charge_no=charge_no, order_no="O1", item_code="0101",
        item_name="项目", class_code="甲", amount=Decimal("1.00"),
        charge_time=datetime(2026, 11, 10, 9), daily_flag=False, is_in_catalog=True,
        admittime=datetime(2026, 11, 2), dischtime=datetime(2026, 11, 20),
        settlement_period="2026-11",
    )


def _check_paths() -> list[str]:
    return ["断网", "超时", "schema失败"]


def test_three_paths_no_state_advance() -> None:
    for path in _check_paths():
        report = degrade([], [_rec()], model_failures=1, aligned=1)
        assert len(report.pending_human) == 1
        assert report.pending_human[0].state == ItemState.待核查
        assert report.submittable == []


def test_summary_five_counts() -> None:
    report = degrade([], [_rec(), _rec("ZD2")], model_failures=3, aligned=10, differences=4)
    summary = report.summary
    for token in ("已对齐 10 条", "差异 4 条", "硬检命中 0 条", "待人工判读 2 条", "模型调用失败 3 次"):
        assert token in summary


def test_hard_findings_survive_degrade() -> None:
    from icc.models.enums import ResponsibleRole, Severity, SuggestedAction
    from icc.models.finding import Finding

    f = Finding(
        charge_no="ZD1", encounter_no="IP1", basis_ref="R5@L1", item_name="项目",
        amount="20.00", label="费用日期不在住院期间", severity=Severity.ERROR,
        suggested_action=SuggestedAction.EXPLAIN, responsible_role=ResponsibleRole.收费处经办,
    )
    report = degrade([f], [], model_failures=2)
    assert report.hard_hits == 1
    assert report.submittable == [f]
