"""T44 逐条确认 + 提交闸门验收：ERROR 未确认禁用按钮（无弹窗）、确认后可用、写审计。"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture()
def app(qtbot):
    from PySide6.QtWidgets import QApplication
    from icc.ui import theme
    a = QApplication.instance()
    assert a is not None
    theme.apply_theme(a)
    return a


def _rows():
    return [
        {"charge_no": "ZD1", "severity": "error", "label": "费用日期越界", "state": "待核查"},
        {"charge_no": "ZD2", "severity": "warning", "label": "超指导价", "state": "待核查"},
    ]


def test_gate_blocks_on_unconfirmed_error(app) -> None:
    from icc.ui.confirm_mode import evaluate_gate
    status = evaluate_gate(_rows())
    assert not status.can_submit
    assert status.blocking_count == 1
    assert "费用日期越界" in status.reason


def test_warning_does_not_block(app) -> None:
    from icc.ui.confirm_mode import evaluate_gate
    rows = [{"charge_no": "ZD2", "severity": "warning", "label": "超指导价", "state": "待核查"}]
    status = evaluate_gate(rows)
    assert status.can_submit


def test_submit_button_disabled_then_enabled(app, qtbot) -> None:
    from icc.ui.confirm_mode import ConfirmPanel
    panel = ConfirmPanel()
    qtbot.addWidget(panel)
    panel.set_operator("op01")
    panel.set_rows(_rows())
    assert not panel.submit_button.isEnabled()  # 按钮态，非弹窗
    panel.select("ZD1")
    panel.confirm_button.click()
    assert panel.submit_button.isEnabled()
    assert "已确认 1" in panel.progress_label.text()


def test_confirm_writes_audit(app, qtbot) -> None:
    from icc.ui.confirm_mode import ConfirmPanel
    panel = ConfirmPanel()
    qtbot.addWidget(panel)
    panel.set_operator("op01")
    panel.set_rows(_rows())
    panel.select("ZD1")
    panel.confirm_button.click()
    events = panel.audit_events()
    assert len(events) == 1
    assert events[0].charge_no == "ZD1" and events[0].action == "confirm"
    assert events[0].operator_code == "op01"
    assert events[0].after_state == "待确认"


def test_submit_signal_guard(app, qtbot) -> None:
    from icc.ui.confirm_mode import ConfirmPanel
    panel = ConfirmPanel()
    qtbot.addWidget(panel)
    panel.set_rows(_rows())
    with qtbot.assertNotEmitted(panel.submitted):
        panel._on_submit()  # 闸门未开，绕过 UI 也不发信号
