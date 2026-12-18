"""T42 按步重放验收：处置单仍 1 张、trace 追加、改判/新增/消失对照。"""

from __future__ import annotations

from icc.batch.replay import (
    STEP_FETCH,
    STEP_JUDGE,
    STEP_MERGE,
    STEP_SUBMIT,
    compare,
    replay,
    steps_from,
)
from icc.models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from icc.models.finding import Finding


def _finding(charge_no="ZD1", label="费用日期不在住院期间"):
    return Finding(
        charge_no=charge_no, encounter_no="IP1", basis_ref="R5@L1", item_name="项目",
        amount="20.00", label=label, severity=Severity.ERROR,
        suggested_action=SuggestedAction.EXPLAIN,
        responsible_role=ResponsibleRole.收费处经办, state=ItemState.待核查,
    )


def test_steps_from_inclusive() -> None:
    assert steps_from(STEP_JUDGE) == (STEP_JUDGE, STEP_MERGE, STEP_SUBMIT)
    assert steps_from(STEP_SUBMIT) == (STEP_SUBMIT,)


def test_compare_three_categories() -> None:
    before = [_finding("ZD1"), _finding("ZD2"), _finding("ZD3")]
    after = [
        _finding("ZD1", "正常不予处理"),  # 改判
        _finding("ZD4"),                   # 新增
        # ZD2 / ZD3 消失
    ]
    diff = compare(before, after)
    assert diff.changed == 1 and diff.added == 1 and diff.removed == 2


def test_replay_reuses_idempotent_receipt() -> None:
    before = [_finding("ZD1")]
    after = [_finding("ZD1")]
    calls = []

    def submit_fn(finding):
        calls.append(finding.charge_no)
        return "RC-FIRST", True  # 命中幂等键，复用首次回执

    trace_events = []
    report = replay(
        "B1", STEP_SUBMIT, before=before, after=after,
        submit_fn=submit_fn, trace=lambda batch, step: trace_events.append(step),
    )
    assert report.writeback_calls == 1 and len(set(calls)) == 1
    assert report.reused_receipts == 1
    assert report.trace_events == [STEP_SUBMIT] and trace_events == [STEP_SUBMIT]


def test_replay_without_submit_step_has_zero_calls() -> None:
    report = replay("B1", STEP_FETCH, before=[], after=[], submit_fn=lambda f: ("X", False))
    assert report.writeback_calls == 0
    assert report.trace_events == [STEP_FETCH, STEP_JUDGE, STEP_MERGE, STEP_SUBMIT]
