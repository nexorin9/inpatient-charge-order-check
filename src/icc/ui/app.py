"""桌面应用入口：QApplication + 令牌主题 + 主窗口 + 系统托盘。

启动顺序固定：

1. 建 QApplication；
2. ``icc.ui.theme.apply_theme(app)`` 注入 ``theme.qss``（令牌唯一真源，界面不写裸值）；
3. 建主窗口与托盘图标；
4. 显示主窗口，进入事件循环。

命令行入口：``python -m icc.ui.app``。
"""

from __future__ import annotations

import sys
from typing import List, Optional

from PySide6.QtWidgets import QApplication

from . import theme
from .main_window import MainWindow
from .tray import TrayIcon


def build_application(argv: Optional[List[str]] = None) -> QApplication:
    """建 QApplication 并注入令牌主题（已有实例时复用，主题重复注入无害）。"""
    app = QApplication.instance()
    if app is None:
        app = QApplication(list(argv) if argv is not None else sys.argv)
    theme.apply_theme(app)
    return app


def build_main_window() -> MainWindow:
    """建主窗口（灰度骨架，不接业务逻辑）。"""
    return MainWindow()


def build_tray(window: MainWindow, on_quit: Optional[object] = None) -> TrayIcon:
    """建系统托盘图标。"""
    return TrayIcon(
        window,
        on_quit=on_quit,
        on_open=window.show,
        on_pull=window.show,
    )


def main(argv: Optional[List[str]] = None) -> int:
    """应用主入口。"""
    app = build_application(argv)
    window = build_main_window()
    build_tray(window, on_quit=app.quit)
    window.show()
    return app.exec()


if __name__ == "__main__":  # pragma: no cover - 命令行入口
    raise SystemExit(main())
