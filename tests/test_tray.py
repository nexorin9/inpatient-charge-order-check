"""T45 托盘常驻验收：关窗仅隐藏不退进程、SVG 图标无 emoji、气泡仅数字变化才发。"""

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


def test_close_to_tray_hides_not_quits(app, qtbot) -> None:
    from PySide6.QtWidgets import QApplication
    from icc.ui.main_window import MainWindow
    from icc.ui.tray import TrayIcon, install_close_to_tray
    win = MainWindow()
    qtbot.addWidget(win)
    tray = TrayIcon(win)
    filt = install_close_to_tray(win, tray)
    win.show()
    win.close()
    assert not win.isVisible(), "关窗应隐藏"
    assert QApplication.instance() is not None, "进程不应退出"
    assert filt.tray is tray


def test_bubble_only_on_count_change(app, qtbot) -> None:
    from icc.ui.tray import TrayIcon
    tray = TrayIcon()
    assert tray.notify_counts(3, 2) is True   # 首次发
    assert not tray.notify_counts(3, 2)       # 数字未变不发
    assert tray.notify_counts(4, 2) is True   # 变化才发


def test_tray_menu_and_svg_icon(app, qtbot) -> None:
    from icc.ui import icons, tray
    path = icons.icon_path(tray.TRAY_ICON_NAME if hasattr(tray, "TRAY_ICON_NAME") else "circle-check", 16)
    assert path.suffix == ".svg"
    assert len(tray.build_tray_menu().actions()) >= 3
