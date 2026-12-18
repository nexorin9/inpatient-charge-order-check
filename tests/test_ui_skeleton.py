"""界面灰度骨架自检（任务 3）。

覆盖验收点：

* 主屏四区齐备：顶部批次条 / 中部差异表格区 / 右侧证据抽屉容器 / 底部状态栏；
* 一屏一个主角：差异表格区占窗口 ≥70% 宽，全窗口只有一个 primary 按钮；
* 差异表格九列列头与列序固定；
* 七态样式（默认 / 悬停 / 按下 / 焦点可见 / 禁用 / 加载 / 空与错）在 theme.qss
  里逐条可查，焦点态存在，每态令牌路径在 tokens.json 里存在；
* 界面源码无裸色值、无 emoji；
* 离屏渲染出 ``out/ui-skeleton-*.png``（真实抓图，不是设计稿）。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
UI_DIR = PROJECT_ROOT / "src" / "icc" / "ui"
QSS_PATH = PROJECT_ROOT / "theme.qss"
TOKENS_PATH = PROJECT_ROOT / "design-system" / "tokens.json"
OUT_DIR = PROJECT_ROOT / "out"

#: 与 cf_ui_ref.py 同源的 emoji 区间（区间一律写成转义形式，避免本文件自身被判为 emoji）。
EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF"
    "\u2600-\u27BF"
    "\U0001F1E6-\U0001F1FF"
    "\u2B00-\u2BFF]"
)
HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")

#: 差异表格的固定列序（与导出列序、spec.md §2 一致）。
EXPECTED_HEADERS = (
    "费用行号",
    "住院流水号",
    "项目",
    "金额",
    "差异类别",
    "责任岗位",
    "严重度",
    "依据条款号",
    "状态",
)

#: 骨架占位行：取自本项目 tests/samples 的**合成**样例（管线自身产出，非真实院内数据）。
SKELETON_ROWS = [
    {
        "charge_no": "ZD2026110003",
        "encounter_no": "IP2026110001",
        "item_name": "一次性使用无菌注射器（带针）",
        "amount": "3.50",
        "label": "费用日期不在住院期间",
        "owner_role": "病区执行记录核查",
        "severity": "error",
        "basis_ref": "医保违规负面清单.md§4 智能审核规则第 6 条",
        "state": "已归因",
    },
    {
        "charge_no": "ZD2026110004",
        "encounter_no": "IP2026110002",
        "item_name": "床位费（普通病房）",
        "amount": "15.00",
        "label": "费用日期不在住院期间",
        "owner_role": "病区执行记录核查",
        "severity": "error",
        "basis_ref": "医保违规负面清单.md§4 智能审核规则第 6 条",
        "state": "已归因",
    },
    {
        "charge_no": "ZD2026110006",
        "encounter_no": "IP2026110003",
        "item_name": "鿓苢（车前草）饮片",
        "amount": "18.60",
        "label": "收费金额超指导价",
        "owner_role": "收费处经办",
        "severity": "warning",
        "basis_ref": "医保结算清单字段规范.md 医疗收费信息第 31 项",
        "state": "待核查",
    },
]


@pytest.fixture()
def themed_app(qtbot):
    """套用令牌主题的 QApplication（离屏）。"""
    from PySide6.QtWidgets import QApplication

    from icc.ui import theme

    app = QApplication.instance()
    assert app is not None
    theme.apply_theme(app, theme.load_tokens(TOKENS_PATH))
    return app


@pytest.fixture()
def window(qtbot, themed_app):
    """主窗口（灰度骨架）。"""
    from icc.ui.main_window import DEFAULT_WINDOW_SIZE, MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    win.resize(DEFAULT_WINDOW_SIZE)
    win.show()
    qtbot.wait(60)
    return win


# --------------------------------------------------------------------------- 主屏结构


def test_main_window_has_four_regions(window) -> None:
    """顶部批次条 / 差异表格区 / 证据抽屉容器 / 底部状态栏齐备。"""
    assert window.batch_bar is not None
    assert window.table_area is not None
    assert window.drawer is not None
    assert window.status is not None
    assert window.table_area.table.objectName() == "iccDifferenceTable"
    assert window.drawer.objectName() == "iccEvidenceDrawer"


def test_table_area_is_the_protagonist(window) -> None:
    """一屏一个主角：差异表格区占窗口 ≥70% 宽。"""
    ratio = window.table_area.width() / window.width()
    assert ratio >= 0.70, f"差异表格区只占 {ratio:.1%} 宽，应 ≥70%"


def test_single_primary_button(window) -> None:
    """全窗口只有一个 primary 按钮（一屏一个主角）。"""
    primaries = window.primary_buttons()
    assert len(primaries) == 1, f"primary 按钮应恰为 1 个，实际 {len(primaries)} 个"
    assert primaries[0].text() == "拉今日费用"


def test_batch_bar_has_filters_and_one_pull_button(window) -> None:
    """批次条带四组筛选 + 一个主按钮。"""
    assert list(window.batch_bar.filters) == ["结算期间", "病区", "差异类别", "责任岗位"]
    assert window.batch_bar.pull_button.property("variant") == "primary"


def test_status_bar_shows_connection_state(window) -> None:
    """底部状态栏显示 HIS 连接状态（不与表格争视觉权重）。"""
    assert "HIS" in window.connection_label.text()


# --------------------------------------------------------------------------- 表格模型


def test_table_model_columns_fixed(window) -> None:
    """九列列头与列序固定。"""
    from icc.ui.table_model import COLUMNS

    assert tuple(c.header for c in COLUMNS) == EXPECTED_HEADERS
    model = window.table_model()
    assert model.columnCount() == len(EXPECTED_HEADERS)
    for index, header in enumerate(EXPECTED_HEADERS):
        assert model.headerData(index, 1) == header


def test_table_model_data_renders_amount_and_severity(window) -> None:
    """灌入骨架行后：金额两位小数右对齐，严重度取语义色。"""
    from PySide6.QtCore import Qt

    window.set_rows(SKELETON_ROWS)
    model = window.table_model()
    assert model.rowCount() == len(SKELETON_ROWS)

    amount_index = EXPECTED_HEADERS.index("金额")
    value = model.data(model.index(0, amount_index))
    assert value == "3.50"

    alignment = model.data(model.index(0, amount_index), Qt.ItemDataRole.TextAlignmentRole)
    assert alignment & Qt.AlignmentFlag.AlignRight

    severity_index = EXPECTED_HEADERS.index("严重度")
    colour = model.data(model.index(0, severity_index), Qt.ItemDataRole.ForegroundRole)
    assert colour is not None, "严重度列应取语义色（danger / warning）"


def test_empty_state_visible_when_no_rows(window) -> None:
    """无数据时显示空态面板，且文案含下一步动作。"""
    from PySide6.QtWidgets import QLabel

    panel = window.table_area.empty_panel
    assert panel.isVisibleTo(window)
    labels = panel.findChildren(QLabel)
    texts = [w.text() for w in labels]
    assert any("尚未拉取今日费用明细" in t for t in texts), "空态须写清现在是什么"
    assert any("拉今日费用" in t for t in texts), "空态须给出下一步动作"


# --------------------------------------------------------------------------- 七态


def test_seven_states_selectors_in_qss() -> None:
    """七态样式在 theme.qss 里逐条可查。"""
    from icc.ui import states

    qss = QSS_PATH.read_text(encoding="utf-8")
    for state in states.STATES:
        for selector in states.selectors_for(state):
            assert selector in qss, f"theme.qss 里找不到「{state}」态规则：{selector}"


def test_focus_state_present() -> None:
    """焦点可见态存在（QSS 无 outline，用 2px ring 边框表达）。"""
    from icc.ui import states, theme

    qss = QSS_PATH.read_text(encoding="utf-8")
    assert ":focus" in qss
    tokens = theme.load_tokens(TOKENS_PATH)
    assert theme.token(tokens, "color.ring") in qss
    assert "color.ring" in states.tokens_for("focus")


def test_state_tokens_exist_in_tokens_json() -> None:
    """每态用到的令牌路径在 tokens.json 里真实存在。"""
    from icc.ui import states, theme

    tokens = theme.load_tokens(TOKENS_PATH)
    flat = theme.flatten(tokens)
    for state in states.STATES:
        for path in states.tokens_for(state):
            assert path in flat, f"「{state}」态引用了不存在的令牌：{path}"


def test_apply_state_writes_qss_property(qtbot) -> None:
    """apply_state 把 state 属性写到控件上。"""
    from PySide6.QtWidgets import QWidget

    from icc.ui import states

    widget = QWidget()
    states.apply_state(widget, "error")
    assert widget.property("state") == "error"
    states.apply_state(widget, "loading")
    assert widget.property("state") == "loading"
    with pytest.raises(ValueError):
        states.apply_state(widget, "不存在的状态")


# --------------------------------------------------------------------------- 源码纪律


def test_ui_source_has_no_emoji() -> None:
    """界面源码无 emoji 当图标。"""
    offenders = []
    for path in sorted(UI_DIR.rglob("*.py")):
        hits = EMOJI_RE.findall(path.read_text(encoding="utf-8"))
        if hits:
            offenders.append((path.name, sorted(set(hits))))
    assert not offenders, f"界面源码出现 emoji：{offenders}"


def test_ui_source_has_no_bare_colors() -> None:
    """界面源码无裸色值（颜色一律走令牌）。"""
    offenders = []
    for path in sorted(UI_DIR.rglob("*.py")):
        hits = HEX_RE.findall(path.read_text(encoding="utf-8"))
        if hits:
            offenders.append((path.name, hits))
    assert not offenders, f"界面源码出现裸色值：{offenders}"


def test_tray_icon_comes_from_svg() -> None:
    """托盘图标取自 assets/icons 的 SVG（不是 PNG、不是 emoji）。"""
    from icc.ui import icons, tray

    path = icons.icon_path(tray.TRAY_ICON_NAME, 16)
    assert path.suffix == ".svg"
    assert path.is_file()
    assert "currentColor" in path.read_text(encoding="utf-8")
    assert tray.MENU_OPEN and tray.MENU_PULL and tray.MENU_QUIT


def test_app_bootstraps_theme_and_tray(qtbot, themed_app) -> None:
    """应用入口：启动时加载 theme.qss，主窗口与托盘都能建起来。"""
    from icc.ui.app import build_application, build_main_window, build_tray

    app = build_application([])
    assert app.styleSheet(), "QApplication 启动时必须加载 theme.qss"
    assert "QTableView" in app.styleSheet()

    window = build_main_window()
    qtbot.addWidget(window)
    tray = build_tray(window, on_quit=app.quit)
    assert not tray.icon().isNull(), "托盘图标为空"
    assert tray.menu() is not None
    assert len(tray.menu().actions()) >= 3


# --------------------------------------------------------------------------- 离屏渲染


def _distinct_colours(pixmap, step: int = 8) -> int:
    """抽样统计不同颜色数（判断是否空白图）。"""
    image = pixmap.toImage()
    colours = set()
    for x in range(0, image.width(), step):
        for y in range(0, image.height(), step):
            colours.add(image.pixelColor(x, y).rgba())
    return len(colours)


def test_render_skeleton_screenshots(window) -> None:
    """离屏渲染主屏骨架图到 out/ui-skeleton-*.png（真实抓图）。"""
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    empty_png = OUT_DIR / "ui-skeleton-empty.png"
    window.grab().save(str(empty_png))
    assert empty_png.is_file() and empty_png.stat().st_size > 2000

    window.set_rows(SKELETON_ROWS)
    window.grab().save(str(OUT_DIR / "ui-skeleton-filled.png"))

    filled_png = OUT_DIR / "ui-skeleton-filled.png"
    assert filled_png.is_file() and filled_png.stat().st_size > 2000


def test_screenshots_are_not_blank(window) -> None:
    """抓图不是空白：颜色数足够（说明布局真的渲染出来了）。"""
    from PySide6.QtGui import QPixmap

    pixmap = QPixmap(window.size())
    pixmap.fill()
    window.render(pixmap)
    assert _distinct_colours(pixmap) >= 3, "抓图几乎空白，界面没有真正渲染"
