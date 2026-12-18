"""T11 Finding 四元证据锚点模型验收。"""

from __future__ import annotations

import pytest

from icc.models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from icc.models.finding import Finding


def _finding(**overrides) -> Finding:
    payload = dict(
        charge_no="ZD1",
        encounter_no="IP1",
        order_no="O1",
        execution_no="EX1",
        basis_ref="医保违规负面清单.md§4",
        item_name="测试项目",
        amount="18.60",
        label="费用日期不在住院期间",
        severity=Severity.ERROR,
        suggested_action=SuggestedAction.EXPLAIN,
        responsible_role=ResponsibleRole.收费处经办,
    )
    payload.update(overrides)
    return Finding(**payload)


def test_four_anchors_present() -> None:
    finding = _finding()
    for key in ("charge_no", "order_no", "execution_no", "basis_ref"):
        assert getattr(finding, key)


def test_action_enum_closed() -> None:
    for value in ("stop", "refund", "supplement", "explain"):
        assert _finding(suggested_action=SuggestedAction(value)).suggested_action.value == value
    with pytest.raises(ValueError):
        SuggestedAction("随意处置")


def test_execution_no_can_be_none_but_explicit() -> None:
    finding = _finding(execution_no=None)
    assert finding.execution_no is None
    assert "execution_no" in Finding.model_fields


def test_no_patient_identifiable_fields() -> None:
    fields = set(Finding.model_fields)
    assert not {"姓名", "身份证", "住院号", "patient_name", "id_card"} & fields


def test_default_state_is_pending_review() -> None:
    assert _finding().state == ItemState.待核查


def test_severity_closed() -> None:
    assert _finding(severity=Severity.WARNING).severity == Severity.WARNING
    with pytest.raises(ValueError):
        Severity("critical")
