"""T31 人工改判边界验收：覆盖生效、缺原因被拒、模型 verdict 无法进写回体。"""

from __future__ import annotations

import pytest

from icc.models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from icc.models.finding import Finding
from icc.model.human_override import (
    OverrideError,
    OverrideLog,
    build_writeback_body,
)


def _finding(state=ItemState.待核查):
    return Finding(
        charge_no="ZD1", encounter_no="IP1", basis_ref="R5@L1", item_name="项目",
        amount="20.00", label="费用日期不在住院期间", severity=Severity.ERROR,
        suggested_action=SuggestedAction.EXPLAIN, responsible_role=ResponsibleRole.收费处经办,
        state=state,
    )


def test_override_applies_and_logs() -> None:
    log = OverrideLog()
    updated = log.apply(
        _finding(), new_label="正常不予处理", new_severity=Severity.WARNING,
        operator_code="op01", reason="核对后为宽限窗口内", confirmation_path=True,
    )
    assert updated.label == "正常不予处理" and updated.severity == Severity.WARNING
    assert len(log.records) == 1 and log.records[0].operator_code == "op01"
    assert log.export()[0]["reason"] == "核对后为宽限窗口内"


def test_missing_reason_rejected() -> None:
    with pytest.raises(OverrideError):
        OverrideLog().apply(_finding(), new_label="x", new_severity=Severity.WARNING,
                            operator_code="op", reason="", confirmation_path=True)


def test_non_confirmation_path_rejected() -> None:
    with pytest.raises(OverrideError):
        OverrideLog().apply(_finding(), new_label="x", new_severity=Severity.WARNING,
                            operator_code="op", reason="r", confirmation_path=False)


def test_model_verdict_cannot_enter_writeback() -> None:
    # 模型输出后条目仍是 待核查 → 写回体拒绝
    with pytest.raises(OverrideError):
        build_writeback_body(_finding(state=ItemState.待核查))
    # 只有 confirm() 后（待确认/已提交）才可
    body = build_writeback_body(_finding(state=ItemState.待确认))
    assert body["charge_no"] == "ZD1" and "action" in body
