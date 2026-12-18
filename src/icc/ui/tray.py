"""系统托盘：图标取自 ``assets/icons`` 的 SVG（禁 emoji），右键菜单三项。

托盘常驻的完整行为（关窗退回托盘、待确认气泡计数、显式退出）由收尾任务补齐；
本任务搭骨架：图标 + 菜单 + 三个动作的回调入口。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from PySide6.QtCore import QEvent, QObject
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

from . import icons

#: 托盘图标名（Lucide SVG）。
TRAY_ICON_NAME = "list-checks"

#: 托盘悬浮提示。
TRAY_TOOLTIP = "住院费用医嘱核查系统"

#: 菜单项文案。
MENU_OPEN = "打开主窗"
MENU_PULL = "立即拉今日费用"
MENU_QUIT = "退出"


def tray_icon(size: int = 16) -> QIcon:
    """托盘图标：来自 ``assets/icons`` 的 SVG（不是 PNG 缩放，更不是 emoji）。"""
    return icons.icon(TRAY_ICON_NAME, size)


def build_tray_menu(
    parent: Optional[QWidget] = None,
    on_quit: Optional[Callable] = None,
    on_open: Optional[Callable] = None,
    on_pull: Optional[Callable] = None,
) -> QMenu:
    """托盘右键菜单：打开主窗 / 立即拉今日费用 / 退出。"""
    menu = QMenu(parent)
    act_open = menu.addAction(icons.icon("panel-right", 16), MENU_OPEN)
    act_pull = menu.addAction(icons.icon("refresh-cw", 16), MENU_PULL)
    menu.addSeparator()
    act_quit = menu.addAction(icons.icon("circle-x", 16), MENU_QUIT)
    if on_open is not None:
        act_open.triggered.connect(on_open)
    if on_pull is not None:
        act_pull.triggered.connect(on_pull)
    if on_quit is not None:
        act_quit.triggered.connect(on_quit)
    return menu


class TrayIcon(QSystemTrayIcon):
    """系统托盘图标（骨架）。"""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        on_quit: Optional[Callable] = None,
        on_open: Optional[Callable] = None,
        on_pull: Optional[Callable] = None,
    ) -> None:
        super().__init__(tray_icon(16), parent)
        self.setToolTip(TRAY_TOOLTIP)
        self._menu = build_tray_menu(
            parent, on_quit=on_quit, on_open=on_open, on_pull=on_pull
        )
        self.setContextMenu(self._menu)
        self._last_counts: tuple[int, int] | None = None

    def menu(self) -> QMenu:
        """右键菜单（保持引用，避免被回收）。"""
        return self._menu

    # ---------------------------------------------------------------- 气泡计数

    def notify_counts(self, pending_confirm: int, needs_supplement: int) -> bool:
        """待确认 / 待补计数：仅当数字变化时发气泡，避免打扰。

        返回是否真的发了气泡（供自检"数字变化才发"）。
        """
        new_counts = (int(pending_confirm), int(needs_supplement))
        if new_counts == self._last_counts:
            return False
        self._last_counts = new_counts
        message = f"待确认 {pending_confirm} 条 · 待补 {needs_supplement} 条"
        self.showMessage(TRAY_TOOLTIP, message, QSystemTrayIcon.MessageIcon.Information)
        self.setToolTip(f"{TRAY_TOOLTIP} · {message}")
        return True


class CloseToTrayFilter(QObject):
    """关窗事件过滤器：拦截 close → hide，进程不退出。

    退出只走托盘菜单的显式退出（调用方 on_quit）。
    """

    def __init__(self, tray: TrayIcon, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.tray = tray

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Close and isinstance(event, QCloseEvent):
            obj.hide()
            event.ignore()
            return True
        return super().eventFilter(obj, event)


def install_close_to_tray(window: QWidget, tray: TrayIcon) -> CloseToTrayFilter:
    """给窗口装上「关窗退回托盘」过滤器。"""
    from PySide6.QtCore import Qt

    filt = CloseToTrayFilter(tray, window)
    window.installEventFilter(filt)
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
    return filt
