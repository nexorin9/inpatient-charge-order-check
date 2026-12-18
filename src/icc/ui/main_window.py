"""主屏骨架：顶部批次条 + 中部差异表格区 + 右侧证据抽屉容器 + 底部状态栏。

本任务只搭**灰度骨架**：静态文案、布局比例、空态提示，**不接业务逻辑**。
取数在 ``icc.adapters``、判定在 ``icc.rules``，由后续任务接线。

布局纪律（一屏一个主角，见 ``docs/concepts/visual-target.md``）：

* 差异表格是唯一主角，占窗口 ≥70% 宽；
* 顶部批次条与底部状态栏不与表格争视觉权重；
* 全窗口只有一个 primary 按钮（「拉今日费用」），其余一律 ghost / 无边框；
* 右侧证据抽屉容器为收起态占位，只做容器不做内容（内容由抽屉任务补齐）。
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from . import icons, states
from .table_model import COLUMNS, COLUMN_HEADERS, ChargeFindingTableModel

WINDOW_TITLE = "住院费用与医嘱差异核查"

#: 差异表格占宽度的目标比例（视觉目标卡要求 ≥70%，留出余量）。
TABLE_WIDTH_RATIO = 0.75

#: 证据抽屉容器占宽度的比例（其余归差异表格，保证表格 ≥70%）。
DRAWER_WIDTH_RATIO = 0.22

#: 主窗口默认尺寸（px）：核查类工具按宽屏办公场景起手，九列才有落脚处。
DEFAULT_WINDOW_SIZE = QSize(1440, 860)

#: 空态面板图标（Lucide SVG）。
EMPTY_STATE_ICON = "file-search"

#: 证据抽屉容器图标（Lucide SVG）。
DRAWER_ICON = "panel-right"

#: 主按钮图标（Lucide SVG）。
PULL_ICON = "refresh-cw"

#: 批次条上的筛选项（骨架阶段为静态选项，取数接线后由适配层填充）。
FILTERS: List[tuple] = (
    ("结算期间", ("2026-11", "2026-10")),
    ("病区", ("全部病区", "心内科", "普外科")),
    ("差异类别", ("全部类别", "费用日期越界", "超指导价", "无医嘱收费")),
    ("责任岗位", ("全部岗位", "收费处经办", "病区执行记录核查", "医嘱与政策依据核查")),
)

#: 证据抽屉容器的占位说明（四段证据，见证据抽屉任务）。
EVIDENCE_SECTIONS: List[str] = (
    "费用行原值",
    "对应医嘱",
    "执行记录",
    "依据条款原文",
)


def _caption(text: str) -> QLabel:
    """次级说明文字（12px 弱色）。"""
    label = QLabel(text)
    label.setProperty("role", "caption")
    return label


class EmptyStatePanel(QWidget):
    """表格空态面板：图标 + 标题 + 说明 + 下一步动作。

    挂在表格 viewport 上方并随 viewport 一起缩放，**表头始终可见**。
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("iccEmptyStatePanel")
        states.apply_state(self, "empty")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        icon_label = QLabel()
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setPixmap(icons.icon_pixmap(EMPTY_STATE_ICON, 20))
        layout.addWidget(icon_label)

        title = QLabel(states.copy_for("empty")["title"])
        title.setProperty("role", "subtitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        hint = QLabel(states.copy_for("empty")["hint"])
        hint.setProperty("role", "caption")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        layout.addWidget(hint)

        nxt = QLabel(states.copy_for("empty")["next"])
        nxt.setProperty("role", "info")
        nxt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        nxt.setWordWrap(True)
        layout.addWidget(nxt)

    def show_state(self, state: str) -> None:
        """切换空 / 错 / 加载三态的文案。"""
        copy = states.copy_for(state)
        widgets = self.findChildren(QLabel)
        if len(widgets) >= 3:
            widgets[1].setText(copy["title"])
            widgets[2].setText(copy["hint"])
            widgets[3].setText(copy["next"])
        states.apply_state(self, "empty" if state == "empty" else state)


class TableArea(QWidget):
    """差异表格区：表格（主角）+ 覆盖在 viewport 上的空态面板。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("iccTableArea")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.table = QTableView(self)
        self.table.setObjectName("iccDifferenceTable")
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        from PySide6.QtWidgets import QHeaderView

        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)
        # 虚拟滚动前提：行高统一，Qt 无需逐行测量（>200 行时由 model 分页放出）。
        # QTableView 无 setUniformRowHeights（那是 QTreeView 的），用固定行高模式表达。
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setFixedHeight(40)
        self.table.horizontalHeader().setStretchLastSection(False)
        layout.addWidget(self.table)

        self.empty_panel = EmptyStatePanel(self.table.viewport())
        self.table.viewport().installEventFilter(self)
        self._sync_empty_state()

    # ---------------------------------------------------------------- 空态

    def _sync_empty_state(self) -> None:
        model = self.table.model()
        empty = model is None or model.rowCount() == 0
        self.empty_panel.setVisible(empty)
        if empty:
            self._layout_empty_panel()

    def _layout_empty_panel(self) -> None:
        rect = self.table.viewport().rect()
        margin = 16
        self.empty_panel.setGeometry(
            rect.adjusted(margin, margin, -margin, -margin)
        )

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self.table.viewport() and event.type() == QEvent.Type.Resize:
            self._layout_empty_panel()
        return super().eventFilter(obj, event)

    def show_state(self, state: str) -> None:
        """把空态面板切到指定状态（empty / error / loading）。"""
        self.empty_panel.show_state(state)
        self.empty_panel.setVisible(True)

    # ---------------------------------------------------------------- 便捷入口

    def model(self) -> ChargeFindingTableModel:
        return self.table.model()

    def set_rows(self, rows: Iterable[Dict[str, Any]]) -> None:
        self.table.model().set_rows(rows)
        self._sync_empty_state()


class BatchBar(QWidget):
    """顶部批次条：筛选条件 + 唯一主按钮。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("iccBatchBar")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)

        title = QLabel("日结差异核查")
        title.setProperty("role", "subtitle")
        layout.addWidget(title)

        self.filters: Dict[str, QComboBox] = {}
        for label_text, items in FILTERS:
            layout.addWidget(_caption(label_text))
            combo = QComboBox(self)
            combo.setObjectName(f"iccFilter_{label_text}")
            combo.addItems(items)
            self.filters[label_text] = combo
            layout.addWidget(combo)

        layout.addStretch(1)

        self.pull_button = QPushButton("拉今日费用")
        self.pull_button.setObjectName("iccPullTodayButton")
        self.pull_button.setProperty("variant", "primary")
        self.pull_button.setIcon(icons.icon(PULL_ICON, 16))
        self.pull_button.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addWidget(self.pull_button)


class EvidenceDrawerContainer(QFrame):
    """右侧证据抽屉容器（收起态占位，内容由抽屉任务补齐）。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("iccEvidenceDrawer")
        self.setProperty("role", "card")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(8)
        icon_label = QLabel()
        icon_label.setPixmap(icons.icon_pixmap(DRAWER_ICON, 16))
        header.addWidget(icon_label)
        header_text = QLabel("证据抽屉")
        header_text.setProperty("role", "subtitle")
        header.addWidget(header_text)
        header.addStretch(1)
        layout.addLayout(header)

        layout.addWidget(_caption("选中差异行后展开，三段证据对照："))

        for section in EVIDENCE_SECTIONS:
            item = QLabel(section)
            item.setProperty("role", "caption")
            layout.addWidget(item)

        layout.addStretch(1)


class MainWindow(QMainWindow):
    """住院费用医嘱核查系统主窗口（灰度骨架）。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(DEFAULT_WINDOW_SIZE)

        central = QWidget(self)
        central.setObjectName("iccCentral")
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(8)

        self.batch_bar = BatchBar(central)
        root.addWidget(self.batch_bar)

        divider = QFrame(central)
        divider.setObjectName("iccBatchBarDivider")
        divider.setProperty("role", "divider")
        divider.setFixedHeight(1)
        root.addWidget(divider)

        self.splitter = QSplitter(Qt.Orientation.Horizontal, central)
        self.splitter.setObjectName("iccMainSplitter")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(6)

        self.table_area = TableArea(self.splitter)
        self.drawer = EvidenceDrawerContainer(self.splitter)
        self.splitter.addWidget(self.table_area)
        self.splitter.addWidget(self.drawer)
        self.splitter.setStretchFactor(0, 73)
        self.splitter.setStretchFactor(1, 27)
        self.splitter.setSizes([920, 340])
        root.addWidget(self.splitter, 1)

        self.setCentralWidget(central)

        self.status = QStatusBar(self)
        self.status.setObjectName("iccStatusBar")
        self.connection_label = _caption("HIS 未连接 · 凭据待配置")
        self.status.addWidget(self.connection_label)
        self.period_label = _caption("结算期间 —")
        self.status.addPermanentWidget(self.period_label)
        self.setStatusBar(self.status)

        self._model = ChargeFindingTableModel(parent=self.table_area)
        self.table_area.table.setModel(self._model)
        self._model.modelReset.connect(self.table_area._sync_empty_state)
        self._model.rowsInserted.connect(self.table_area._sync_empty_state)
        self._model.rowsRemoved.connect(self.table_area._sync_empty_state)

        self._apply_column_widths()

    # ---------------------------------------------------------------- 布局纪律

    def _apply_column_widths(self) -> None:
        """列宽：固定列按预算给定，「项目」列伸缩吃掉剩余宽度（不出现横向滚动条）。"""
        from PySide6.QtWidgets import QHeaderView

        header = self.table_area.table.horizontalHeader()
        header.setStretchLastSection(False)
        for index, column in enumerate(COLUMNS):
            if column.stretch:
                header.setSectionResizeMode(index, QHeaderView.ResizeMode.Stretch)
            else:
                header.setSectionResizeMode(index, QHeaderView.ResizeMode.Interactive)
                header.resizeSection(index, column.width)

    def _apply_splitter_ratio(self) -> None:
        """把证据抽屉压到固定比例，剩下的宽度全部留给差异表格。

        抽屉宽度用 ``setFixedWidth`` 钉死：QSplitter 只在两个子控件都允许伸缩时
        才按 stretch 系数分配，钉死一侧后表格宽度才是确定的。
        """
        drawer_width = int(self.width() * DRAWER_WIDTH_RATIO)
        drawer_width = max(drawer_width, self.drawer.minimumSizeHint().width())
        self.drawer.setFixedWidth(drawer_width)
        total = self.splitter.width()
        if total <= 0:
            return
        left = max(total - drawer_width - self.splitter.handleWidth(), 0)
        self.splitter.setSizes([left, drawer_width])

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply_splitter_ratio()

    # ---------------------------------------------------------------- 对外入口

    def table_model(self) -> ChargeFindingTableModel:
        return self._model

    def set_rows(self, rows: Iterable[Dict[str, Any]]) -> None:
        """灌入差异行（后续任务由取数层调用）。"""
        self._model.set_rows(rows)

    def show_state(self, state: str) -> None:
        """把表格区切到指定状态（empty / error / loading）。"""
        self.table_area.show_state(state)

    def primary_buttons(self) -> List[QPushButton]:
        """全窗口 primary 变体按钮（一屏一个主角的自检入口）。"""
        return [
            b
            for b in self.findChildren(QPushButton)
            if b.property("variant") == "primary"
        ]
