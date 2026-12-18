"""T12 双层状态机验收：非法跃迁被拒、confirm 唯一入口、幂等键可复现。"""

from __future__ import annotations

import hashlib

import pytest

from icc.models.enums import (
    BatchState,
    ItemState,
    ResponsibleRole,
    Severity,
    SuggestedAction,
)
from icc.models.finding import Finding
from icc.models.state_machine import (
    E_INVALID_STATE,
    Confirmation,
    StateTransitionError,
    can_transition,
    confirm,
    mark_receipted,
    mark_submitted,
    transition,
)
from icc.writeback.idempotency import compute_idempotency_key, evidence_hash


def _finding(state=ItemState.待核查):
    return Finding(
        charge_no="ZD1", encounter_no="IP1", basis_ref="R5@L1", item_name="项目",
        amount="20.00", label="费用日期不在住院期间", severity=Severity.ERROR,
        suggested_action=SuggestedAction.EXPLAIN, responsible_role=ResponsibleRole.收费处经办,
        state=state,
    )


def test_illegal_item_transition_rejected() -> None:
    with pytest.raises(StateTransitionError) as exc:
        transition(ItemState.待核查, ItemState.已回执)
    assert E_INVALID_STATE in str(exc.value)
    assert exc.value.current == ItemState.待核查.value
    assert exc.value.target == ItemState.已回执.value


def test_illegal_batch_transition_rejected() -> None:
    assert can_transition(BatchState.已初始化, BatchState.取数中, layer="batch")
    with pytest.raises(StateTransitionError):
        transition(BatchState.已完成, BatchState.提交中, layer="batch")


def test_terminal_states_have_no_outgoing() -> None:
    # 已回执是条目唯一真终态；已挂起 / 已退回是可恢复旁路态
    assert not can_transition(ItemState.已回执, ItemState.待核查)
    assert can_transition(ItemState.已挂起, ItemState.待核查)
    for terminal in (BatchState.已完成, BatchState.部分失败, BatchState.已失败):
        assert not can_transition(terminal, BatchState.取数中, layer="batch")


def test_confirm_then_submit_is_only_path() -> None:
    raw = _finding()
    ticket = confirm(raw, operator_code="op01")
    assert isinstance(ticket, Confirmation)
    assert ticket.finding.state is ItemState.待确认
    assert raw.state is ItemState.待核查  # 原件未被就地改动
    submitted = mark_submitted(ticket)
    assert submitted.state is ItemState.已提交
    # 裸 Finding 走不到 mark_submitted（签名只收 Confirmation）
    with pytest.raises(TypeError):
        mark_submitted(raw)  # type: ignore[arg-type]


def test_confirm_requires_operator() -> None:
    with pytest.raises(ValueError):
        confirm(_finding(), operator_code="  ")


def test_mark_receipted_requires_receipt_no() -> None:
    submitted = mark_submitted(confirm(_finding(), operator_code="op"))
    with pytest.raises(ValueError):
        mark_receipted(submitted, receipt_no="")
    assert mark_receipted(submitted, receipt_no="RC1").state is ItemState.已回执


def test_idempotency_key_reproducible_and_evidence_sensitive() -> None:
    kwargs = dict(
        encounter_no="IP1", charge_no="ZD1", action="explain",
        reason_code="费用日期不在住院期间", evidence_refs=["R5@L1", "R11@L2"],
    )
    key1 = compute_idempotency_key(**kwargs)
    key2 = compute_idempotency_key(**kwargs)
    assert key1 == key2 and len(key1) == 64
    changed = compute_idempotency_key(**{**kwargs, "evidence_refs": ["R5@L1", "R11@L3"]})
    assert changed != key1
    # 证据引用顺序无关
    assert evidence_hash(["A", "B"]) == evidence_hash(["B", "A"])
    assert hashlib.sha256(b"x").hexdigest() != key1
