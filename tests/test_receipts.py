"""T38 回执错误码状态机验收：三类已知码各有处置、未识别码 pending_writeback。"""

from __future__ import annotations

from icc.models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from icc.models.finding import Finding
from icc.models.state_machine import confirm, mark_submitted
from icc.writeback.receipts import (
    OUTCOME_PENDING,
    E_AMOUNT_MISMATCH,
    E_DUPLICATE,
    E_INVALID_STATE,
    OUTCOME_REVIEW,
    OUTCOME_RETURNED,
    OUTCOME_SUCCESS,
    apply_decision,
    decide,
)


def _submitted():
    f = Finding(
        charge_no="ZD1", encounter_no="IP1", basis_ref="R5@L1", item_name="项目",
        amount="20.00", label="费用日期不在住院期间", severity=Severity.ERROR,
        suggested_action=SuggestedAction.EXPLAIN, responsible_role=ResponsibleRole.收费处经办,
    )
    return mark_submitted(confirm(f, operator_code="op"))


def test_success_with_receipt() -> None:
    d = decide({"receipt_no": "RC1", "accepted": True, "message": "ok"})
    assert d.outcome == OUTCOME_SUCCESS and d.receipt_no == "RC1"
    assert apply_decision(_submitted(), d).state is ItemState.已回执


def test_duplicate_code_reuses_first_receipt() -> None:
    d = decide({"accepted": False, "error_code": E_DUPLICATE, "receipt_no": "RC-FIRST"})
    assert d.outcome == OUTCOME_SUCCESS and d.receipt_no == "RC-FIRST"


def test_invalid_state_returns_to_pending() -> None:
    d = decide({"accepted": False, "error_code": E_INVALID_STATE})
    assert d.outcome == OUTCOME_RETURNED and d.next_state is ItemState.待核查
    assert apply_decision(_submitted(), d).state is ItemState.待核查


def test_amount_mismatch_suspends_for_review() -> None:
    d = decide({"accepted": False, "error_code": E_AMOUNT_MISMATCH})
    assert d.outcome == OUTCOME_REVIEW and d.next_state is ItemState.已挂起
    assert apply_decision(_submitted(), d).state is ItemState.已挂起


def test_unknown_code_keeps_state() -> None:
    f = _submitted()
    d = decide({"accepted": False, "error_code": "E_WAT", "message": "原始响应"})
    assert d.outcome == OUTCOME_PENDING and d.next_state is None
    assert apply_decision(f, d).state is f.state is ItemState.已提交
