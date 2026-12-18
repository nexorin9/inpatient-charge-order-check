"""离屏渲染 theme.qss 预览图。

用途：令牌与主题落盘后，用**真实的 Qt 渲染**把控件板与表格板抓成 PNG，
放进 ``docs/screenshots/`` 作为设计系统的实测证据。

说明（写给读图的人）：这两张是**主题的真实离屏渲染**，不是产品主屏截图；
产品主屏 / 空态 / 错态 / 加载态截图由收尾任务（task 16）采集。

跑法：

    QT_QPA_PLATFORM=offscreen python3 scripts/render_theme_preview.py
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt  # noqa: E402
from PySide6.QtGui import QPixmap  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QStatusBar,
    QTabBar,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from icc.ui import icons, theme  # noqa: E402

SHOTS_DIR = PROJECT_ROOT / "docs" / "screenshots"
FINDINGS_CSV = PROJECT_ROOT / "out" / "findings.csv"


class PreviewTableModel(QAbstractTableModel):
    """只读表格模型（预览用）：列表数据 → QAbstractTableModel。"""

    HEADERS = ["费用行号", "住院流水号", "项目", "金额", "差异类别", "责任岗位", "严重度", "依据条款号", "状态"]

    def __init__(self, rows: list[list[str]]) -> None:
        super().__init__()
        self._rows = rows

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802 - Qt 命名
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: N802 - Qt 命名
        return 0 if parent.isValid() else len(self.HEADERS)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        value = self._rows[index.row()][index.column()]
        if role == Qt.DisplayRole:
            return value
        if role == Qt.TextAlignmentRole and index.column() == 3:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):  # noqa: N802 - Qt 命名
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return None


#: 差异清单 CSV 列名 → 预览表列序（按名取列，不按位置，避免错位）。
_DISPLAY_COLUMNS = [
    ("费用行号", "费用行号"),
    ("住院流水号", "住院流水号"),
    ("项目名称", "项目"),
    ("金额", "金额"),
    ("差异类别", "差异类别"),
    ("责任岗位", "责任岗位"),
    ("严重度", "严重度"),
    ("依据条款号", "依据条款号"),
    ("状态", "状态"),
]


def _read_findings() -> list[list[str]]:
    """读 task 1 真实产出的差异清单 out/findings.csv，按列名对齐到预览表列序。"""
    if not FINDINGS_CSV.is_file():
        return []
    with FINDINGS_CSV.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader, None)
        if header is None:
            return []
        index = {name: pos for pos, name in enumerate(header)}
        missing = [src for src, _ in _DISPLAY_COLUMNS if src not in index]
        if missing:
            raise KeyError(f"差异清单缺少列：{missing}")
        out = []
        for row in reader:
            if not row:
                continue
            out.append([row[index[src]] if index[src] < len(row) else "" for src, _ in _DISPLAY_COLUMNS])
        return out


def _fixed(label):
    """标签按内容高度排布，避免被布局拉伸（标题与说明之间不该有大空档）。"""
    from PySide6.QtWidgets import QSizePolicy

    label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    return label


def _controls_board(tokens) -> QWidget:
    """控件板：按钮四态、输入、标签页、进度与状态文案。"""
    win = QMainWindow()
    win.setWindowTitle("住院费用医嘱核查系统 · 主题预览")
    body = QWidget()
    layout = QVBoxLayout(body)
    layout.setContentsMargins(24, 20, 24, 16)
    layout.setSpacing(16)

    title = _fixed(QLabel("住院费用医嘱核查系统"))
    title.setProperty("role", "title")
    caption = _fixed(QLabel("批次 2026-11 · 日结前差异核查 · 令牌预览"))
    caption.setProperty("role", "caption")
    layout.addWidget(title)
    layout.addWidget(caption)

    card = QFrame()
    card.setProperty("role", "card")
    card_layout = QVBoxLayout(card)
    card_layout.setContentsMargins(16, 16, 16, 16)
    card_layout.setSpacing(12)

    btn_row = QHBoxLayout()
    primary = QPushButton("拉今日费用")
    primary.setProperty("variant", "primary")
    secondary = QPushButton("导出差异清单")
    secondary.setProperty("variant", "secondary")
    danger = QPushButton("退回条目")
    danger.setProperty("variant", "danger")
    ghost = QPushButton("更多")
    ghost.setProperty("variant", "ghost")
    blocked = QPushButton("提交处置单（ERROR 未确认）")
    blocked.setEnabled(False)
    btn_row.addWidget(primary)
    btn_row.addWidget(secondary)
    btn_row.addWidget(danger)
    btn_row.addWidget(ghost)
    btn_row.addWidget(blocked)
    btn_row.addStretch(1)
    card_layout.addLayout(btn_row)

    input_row = QHBoxLayout()
    normal = QLineEdit()
    normal.setPlaceholderText("住院流水号 / 结算期间")
    errored = QLineEdit("IP2026110002")
    errored.setProperty("state", "error")
    period = QComboBox()
    period.addItems(["2026-11", "2026-10", "2026-09"])
    only_error = QCheckBox("只看 ERROR")
    only_error.setChecked(True)
    input_row.addWidget(normal)
    input_row.addWidget(errored)
    input_row.addWidget(period)
    input_row.addWidget(only_error)
    input_row.addStretch(1)
    card_layout.addLayout(input_row)

    err_label = _fixed(QLabel("费用发生时间早于入院时间，请核对出院后补录"))
    err_label.setProperty("role", "error")
    card_layout.addWidget(err_label)

    tabs = QTabBar()
    tabs.setExpanding(False)
    tabs.addTab("全部差异")
    tabs.addTab("待确认")
    tabs.addTab("待补材料")
    card_layout.addWidget(tabs)

    group = QGroupBox("批次摘要")
    group_layout = QHBoxLayout(group)
    group_layout.setSpacing(32)
    group_layout.setAlignment(Qt.AlignTop)
    for label, role, value in (
        ("已对齐", "caption", "128 条"),
        ("差异", "title", "37 条"),
        ("硬检命中", "caption", "12 条"),
        ("待人工判读", "warning", "9 条"),
    ):
        cap = _fixed(QLabel(label))
        cap.setProperty("role", role)
        num = _fixed(QLabel(value))
        num.setProperty("role", "numeric")
        group_layout.addWidget(cap)
        group_layout.addWidget(num)
    group_layout.addStretch(1)
    card_layout.addWidget(group)

    progress_row = QHBoxLayout()
    progress = QProgressBar()
    progress.setValue(58)
    progress.setProperty("state", "loading")
    progress.setProperty("variant", "line")
    progress.setFormat("")
    progress_text = _fixed(QLabel("正在比对医嘱 58%"))
    progress_text.setProperty("role", "caption")
    progress_row.addWidget(progress, stretch=1)
    progress_row.addWidget(progress_text)
    card_layout.addLayout(progress_row)

    layout.addWidget(card)

    status = QStatusBar()
    status.showMessage("就绪 · 结算期间 2026-11 · 凭据自环境变量读取")
    win.setCentralWidget(body)
    win.setStatusBar(status)
    win.resize(1180, 620)
    return win


def _table_board(rows: list[list[str]]) -> QWidget:
    """表格板：差异清单主表 + 依据条款详情区。"""
    win = QMainWindow()
    win.setWindowTitle("住院费用医嘱核查系统 · 差异清单")
    body = QWidget()
    layout = QVBoxLayout(body)
    layout.setContentsMargins(24, 20, 24, 16)
    layout.setSpacing(12)

    title = _fixed(QLabel("住院费用与医嘱差异清单"))
    title.setProperty("role", "title")
    layout.addWidget(title)

    table = QTableView()
    model = PreviewTableModel(rows)
    table.setModel(model)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QTableView.SelectRows)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(36)
    table.horizontalHeader().setHighlightSections(False)
    table.horizontalHeader().setStretchLastSection(True)
    for column, width in enumerate((110, 115, 185, 80, 150, 125, 70, 215)):
        table.setColumnWidth(column, width)
    layout.addWidget(table, stretch=1)

    drawer = QFrame()
    drawer.setProperty("role", "card")
    drawer_layout = QVBoxLayout(drawer)
    drawer_layout.setContentsMargins(16, 12, 16, 12)
    drawer_layout.setSpacing(6)
    drawer_title = _fixed(QLabel("依据条款"))
    drawer_title.setProperty("role", "subtitle")
    drawer_layout.addWidget(drawer_title)
    for text, role in (
        ("医保违规负面清单.md §4 智能审核规则第 6 条", "caption"),
        ("费用发生日期不在住院起止日期范围内", "info"),
        ("责任岗位：病区执行记录核查 · 严重度 ERROR · 状态 已归因", "caption"),
    ):
        line = _fixed(QLabel(text))
        line.setProperty("role", role)
        line.setWordWrap(True)
        drawer_layout.addWidget(line)
    layout.addWidget(drawer)

    win.setCentralWidget(body)
    win.setStatusBar(QStatusBar())
    win.statusBar().showMessage("已对齐 2 条 · 差异 2 条 · 待确认 2 条")
    win.resize(1180, 620)
    return win


def _grab(widget, path: Path) -> Path:
    widget.show()
    app = QApplication.instance()
    app.processEvents()
    pixmap: QPixmap = widget.grab()
    path.parent.mkdir(parents=True, exist_ok=True)
    pixmap.save(str(path), "PNG")
    widget.close()
    return path


def main() -> int:
    tokens = theme.load_tokens()
    app = QApplication.instance() or QApplication(sys.argv)
    theme.apply_theme(app, tokens)

    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    controls = _grab(_controls_board(tokens), SHOTS_DIR / "theme-preview-controls.png")
    rows = _read_findings()
    table = _grab(_table_board(rows), SHOTS_DIR / "theme-preview-table.png")
    print(f"已渲染 {controls}")
    print(f"已渲染 {table}")
    print(f"图标可用尺寸：{icons.available_sizes()} · 16px 图标 {len(icons.available_icons(16))} 个")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
