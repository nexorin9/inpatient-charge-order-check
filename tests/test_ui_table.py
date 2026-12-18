"""T14 桌面主屏表格验收：列序固定、>200 行虚拟滚动、UI 无裸色值与 emoji。"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
UI_DIR = PROJECT_ROOT / "src" / "icc" / "ui"
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]")
HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")

EXPECTED_HEADERS = (
    "费用行号", "住院流水号", "项目", "金额", "差异类别",
    "责任岗位", "严重度", "依据条款号", "状态",
)


@pytest.fixture()
def app(qtbot):
    from PySide6.QtWidgets import QApplication
    from icc.ui import theme
    a = QApplication.instance()
    assert a is not None
    theme.apply_theme(a)
    return a


def test_column_headers_fixed(app) -> None:
    from icc.ui.table_model import COLUMN_HEADERS
    assert tuple(COLUMN_HEADERS) == EXPECTED_HEADERS


def test_virtual_scroll_paginates(app) -> None:
    from icc.ui.table_model import (
        PAGE_SIZE,
        VIRTUAL_SCROLL_THRESHOLD,
        ChargeFindingTableModel,
    )
    rows = [{"charge_no": f"ZD{i}", "item_name": f"项目{i}"} for i in range(500)]
    model = ChargeFindingTableModel(rows)
    assert model.virtual_scroll_enabled()
    assert model.loaded_row_count() == PAGE_SIZE  # 初始只放一页，不是 500 行
    assert model.rowCount() == PAGE_SIZE and model.canFetchMore()
    model.fetchMore()
    assert model.loaded_row_count() == PAGE_SIZE * 2
    while model.canFetchMore():
        model.fetchMore()
    assert model.loaded_row_count() == 500 and not model.canFetchMore()


def test_small_table_loads_all(app) -> None:
    from icc.ui.table_model import ChargeFindingTableModel
    model = ChargeFindingTableModel([{"charge_no": "ZD1"}] * 10)
    assert not model.virtual_scroll_enabled()
    assert model.loaded_row_count() == 10 and not model.canFetchMore()


def test_uniform_row_heights_and_no_bare_values(app) -> None:
    from PySide6.QtWidgets import QHeaderView
    from icc.ui.main_window import MainWindow
    win = MainWindow()
    assert win.table_area.table.verticalHeader().sectionResizeMode(0) == QHeaderView.ResizeMode.Fixed
    offenders_hex, offenders_emoji = [], []
    for path in sorted(UI_DIR.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        if HEX_RE.findall(text):
            offenders_hex.append(path.name)
        if EMOJI_RE.findall(text):
            offenders_emoji.append(path.name)
    assert not offenders_hex, f"界面源码裸色值：{offenders_hex}"
    assert not offenders_emoji, f"界面源码 emoji：{offenders_emoji}"
