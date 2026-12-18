"""T46 UI 八态打磨验收：八态可查、空/错文案含下一步、焦点态、动画降级、非阻断反馈。"""

from __future__ import annotations

from pathlib import Path

from icc.ui import states

QSS_PATH = Path(__file__).resolve().parent.parent / "theme.qss"


def test_eight_states_defined() -> None:
    assert len(states.EIGHT_STATES) == 8
    assert "reduced_motion" in states.EIGHT_STATES
    assert "empty_error" in states.STATES


def test_eight_state_selectors_in_qss() -> None:
    qss = QSS_PATH.read_text(encoding="utf-8")
    for state in states.STATES:
        selectors = states.selectors_for(state)
        for selector in selectors:
            assert selector in qss, f"theme.qss 缺 {state} 的选择器 {selector}"
    # 动效降级：令牌时长可整体置 0
    assert states.durations_with_motion(False)["duration-3"] == 0
    assert states.durations_with_motion(True)["duration-3"] == 240


def test_empty_error_copy_has_next_action() -> None:
    for state in ("empty", "error", "loading"):
        copy = states.copy_for(state)
        assert copy["title"] and copy["hint"]
        assert "下一步" in copy["next"], f"{state} 态缺下一步动作"


def test_focus_selector_present() -> None:
    qss = QSS_PATH.read_text(encoding="utf-8")
    assert ":focus" in qss and "color.ring" not in qss  # 令牌已注入为实际色值
    assert any(':focus' in s for s in states.STATE_SELECTORS["focus"])


def test_feedback_is_non_blocking() -> None:
    assert "已确认" in states.feedback("confirm", charge_no="ZD1")
    text = states.feedback("submit_success", receipt_no="RC1")
    assert "RC1" in text
    assert "待重投" in states.feedback("submit_pending", count=2)
