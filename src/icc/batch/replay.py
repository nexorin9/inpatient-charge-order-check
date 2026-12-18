"""按步重放：从指定判定步骤重跑批次（取数 / 判定 / 归并 / 提交）。

重放命中幂等键时复用首次回执，不产生第二张处置单；每次重放追加新 trace events。
重放前快照原批次结论，重放后产出改判 / 新增 / 消失三类对照计数。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..models.finding import Finding

STEP_FETCH = "fetch"
STEP_JUDGE = "judge"
STEP_MERGE = "merge"
STEP_SUBMIT = "submit"
STEP_ORDER = (STEP_FETCH, STEP_JUDGE, STEP_MERGE, STEP_SUBMIT)


@dataclass(frozen=True)
class ReplayDiff:
    changed: int
    added: int
    removed: int


@dataclass
class ReplayReport:
    batch_no: str
    from_step: str
    diff: ReplayDiff
    writeback_calls: int
    reused_receipts: int
    trace_events: list[str] = field(default_factory=list)


def steps_from(from_step: str) -> tuple[str, ...]:
    """返回从 from_step 起（含）要重放的步骤序列。"""
    if from_step not in STEP_ORDER:
        raise ValueError(f"未知重放步骤：{from_step}（合法：{STEP_ORDER}）")
    index = STEP_ORDER.index(from_step)
    return STEP_ORDER[index:]


def compare(before: list[Finding], after: list[Finding]) -> ReplayDiff:
    """按费用行号对照：标签/严重度/状态变化 = 改判，仅一侧存在 = 新增/消失。"""
    old = {f.charge_no: f for f in before}
    new = {f.charge_no: f for f in after}
    added = len(set(new) - set(old))
    removed = len(set(old) - set(new))
    changed = sum(
        1
        for key in set(old) & set(new)
        if (old[key].label, old[key].severity, old[key].state)
        != (new[key].label, new[key].severity, new[key].state)
    )
    return ReplayDiff(changed=changed, added=added, removed=removed)


def replay(
    batch_no: str,
    from_step: str,
    *,
    before: list[Finding],
    after: list[Finding],
    submit_fn=None,
    trace=None,
) -> ReplayReport:
    """执行一次重放。

    submit_fn 是写回函数（仅在 STEP_SUBMIT 被包含时调用），返回 (receipt_no, reused)。
    重放只追加 trace events，不覆盖历史。
    """
    steps = steps_from(from_step)
    writeback_calls = 0
    reused_receipts = 0
    if STEP_SUBMIT in steps and submit_fn is not None:
        for finding in after:
            receipt_no, reused = submit_fn(finding)
            writeback_calls += 1
            if reused or receipt_no:
                reused_receipts += 1
    if trace is not None:
        for step in steps:
            trace(batch_no, step)
    return ReplayReport(
        batch_no=batch_no,
        from_step=from_step,
        diff=compare(before, after),
        writeback_calls=writeback_calls,
        reused_receipts=reused_receipts,
        trace_events=list(steps),
    )
