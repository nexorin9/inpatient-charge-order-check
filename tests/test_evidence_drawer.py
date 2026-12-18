"""T43 证据抽屉验收：三段可折叠、越界标色、动画取令牌且可关闭。"""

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


def test_detect_anomalies(app) -> None:
    from icc.ui.evidence_drawer import Anomaly, detect_anomalies
    row = {
        "order_start": "2026-11-10T09:00:00",
        "execution_time": "2026-11-09T08:00:00",  # 早于开立 → 倒挂
        "charge_time": "2026-12-01T10:00:00",      # 跨月
        "settlement_period": "2026-11",
    }
    codes = {a.code for a in detect_anomalies(row)}
    assert "TIME_INVERSION" in codes and "CROSS_MONTH" in codes


def test_missing_execution_is_warning_not_verdict(app) -> None:
    from icc.ui.evidence_drawer import detect_anomalies
    found = detect_anomalies({"execution_time": None, "settlement_period": "2026-11"})
    no_exec = next(a for a in found if a.code == "NO_EXECUTION")
    assert no_exec.severity == "warning"
    assert "不代表未执行" in no_exec.message


def test_three_sections_collapsible(app, qtbot) -> None:
    from icc.ui.evidence_drawer import EvidenceDrawer
    drawer = EvidenceDrawer()
    qtbot.addWidget(drawer)
    assert drawer.charge_section.is_expanded()
    drawer.charge_section.set_expanded(False)
    assert not drawer.charge_section.is_expanded()
    assert not drawer.charge_section.content.isVisible()
    drawer.order_section.set_expanded(False)
    drawer.execution_section.set_expanded(False)
    assert not drawer.order_section.is_expanded() and not drawer.execution_section.is_expanded()


def test_timestamps_aligned_and_anomalies_colored(app, qtbot) -> None:
    from icc.ui.evidence_drawer import EvidenceDrawer
    drawer = EvidenceDrawer()
    qtbot.addWidget(drawer)
    codes = drawer.show_finding_with_codes({
        "charge_no": "ZD1", "item_name": "项目", "amount": "20.00",
        "order_start": "2026-11-10T09:00:00",
        "execution_time": "2026-11-09T08:00:00",
        "charge_time": "2026-11-10T10:00:00",
        "settlement_period": "2026-11",
    })
    assert "TIME_INVERSION" in codes
    roles = [lbl.property("role") for lbl in drawer._anomaly_labels]
    assert "error" in roles  # 语义色角色，非裸色值


def test_duration_from_token_and_can_disable(app, qtbot) -> None:
    from icc.ui.evidence_drawer import EvidenceDrawer
    from icc.ui import theme
    drawer = EvidenceDrawer()
    qtbot.addWidget(drawer)
    assert drawer.drawer_duration_ms() == 240  # motion.duration-3
    drawer.set_animations_enabled(False)
    assert drawer.drawer_duration_ms() == 0
    assert theme.motion_durations(theme.load_tokens(), False)["duration-3"] == 0
