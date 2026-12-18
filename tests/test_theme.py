"""令牌与主题自检。

覆盖任务 2 的验收点：
* theme.qss 覆盖 10 类以上控件（逐个点名，不只数数量）
* theme.qss 与 design-system/tokens.json 一致（重生成逐字相等，无游离色值）
* 界面代码除 0 / 1px / 100% 外无裸色值
* 图标文件均为 SVG，源码中无 emoji 字符
* 七态与焦点态在 theme.qss 中逐条可查
* 动效只有三处、关闭动画后时长归零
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
ICON_ROOT = PROJECT_ROOT / "assets" / "icons"

#: 与 cf_ui_ref.py 同源的 emoji 区间（箭头 U+2190-21FF 不算 emoji）。
#: 区间一律写成转义形式，避免本文件自身被判为 emoji。
EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\u2600-\u27BF\U0001F1E6-\U0001F1FF\u2B00-\u2BFF]"
)
HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")

#: theme.qss 必须覆盖的控件（任务书点名的 12 类）。
REQUIRED_WIDGETS = (
    "QMainWindow",
    "QTableView",
    "QHeaderView",
    "QPushButton",
    "QLineEdit",
    "QComboBox",
    "QTabBar",
    "QScrollBar",
    "QToolTip",
    "QStatusBar",
    "QDialog",
    "QMenu",
)

#: 七态在 theme.qss 中的落点关键字。
SEVEN_STATES = {
    "默认": ("QPushButton {",),
    "悬停": (":hover",),
    "按下": (":pressed",),
    "焦点可见": (":focus",),
    "禁用": (":disabled",),
    "加载": ('[state="loading"]',),
    "空与错": ('[state="empty"]', '[state="error"]'),
}


@pytest.fixture(scope="module")
def tokens():
    from icc.ui import theme

    return theme.load_tokens(TOKENS_PATH)


@pytest.fixture(scope="module")
def qss_text() -> str:
    assert QSS_PATH.is_file(), "theme.qss 未生成（跑 python3 -m icc.ui.theme --write）"
    return QSS_PATH.read_text(encoding="utf-8")


# --------------------------------------------------------------------------- 控件覆盖


def test_theme_qss_covers_required_widgets(qss_text: str) -> None:
    """逐个点名核对：theme.qss 覆盖 10 类以上控件。"""
    missing = [w for w in REQUIRED_WIDGETS if w not in qss_text]
    assert not missing, f"theme.qss 未覆盖控件：{missing}"


def test_theme_qss_widget_class_count(qss_text: str) -> None:
    """控件类数 ≥ 12（比任务书的 10 类留余量）。"""
    classes = set(re.findall(r"(?m)^(Q[A-Za-z]+)", qss_text))
    assert len(classes) >= 12, f"theme.qss 只覆盖了 {len(classes)} 类控件：{sorted(classes)}"


def test_theme_qss_states_are_findable(qss_text: str) -> None:
    """七态逐条可查（默认 / 悬停 / 按下 / 焦点 / 禁用 / 加载 / 空与错）。"""
    for state, markers in SEVEN_STATES.items():
        for marker in markers:
            assert marker in qss_text, f"theme.qss 里找不到「{state}」态的规则：{marker}"


def test_theme_qss_has_focus_ring(qss_text: str, tokens) -> None:
    """焦点环用 2px ring 边框表达（QSS 无 outline 属性）。"""
    assert ":focus" in qss_text
    from icc.ui import theme

    ring = theme.token(tokens, "color.ring")
    assert ring in qss_text, "焦点环颜色未落到 theme.qss"


# --------------------------------------------------------------------------- 令牌一致性


def test_theme_qss_is_reproducible_from_tokens(tokens, qss_text: str) -> None:
    """theme.qss 必须能由 tokens.json 原样重新生成（防手改漂移）。"""
    from icc.ui import theme

    assert theme.render_qss(tokens) == qss_text, (
        "theme.qss 与 design-system/tokens.json 不一致：改令牌后须重跑 "
        "python3 -m icc.ui.theme --write"
    )


def test_theme_qss_has_no_color_outside_tokens(tokens, qss_text: str) -> None:
    """theme.qss 里出现的色值必须都能在令牌表里找到（无游离色）。"""
    from icc.ui import theme

    allowed = {value.upper() for value in theme.flatten(tokens).values()}
    stray = [c for c in theme.qss_color_values(qss_text) if c.upper() not in allowed]
    assert not stray, f"theme.qss 出现令牌表以外的色值：{sorted(set(stray))}"


def test_tokens_cover_baseline_groups(tokens) -> None:
    """令牌组齐全：颜色、字体、字号、间距、圆角、动效、表格、层级。"""
    from icc.ui import theme

    flat = theme.flatten(tokens)
    for group in (
        "color.primary",
        "color.on-primary",
        "color.background",
        "color.surface",
        "color.border",
        "color.text",
        "color.text-muted",
        "color.ring",
        "font.sans",
        "font.mono",
        "font-size.base",
        "space.4",
        "radius.md",
        "motion.duration-3",
        "table.row-height",
        "elevation.1",
    ):
        assert group in flat, f"令牌缺少：{group}"


def test_semantic_four_colors_present_and_distinct(tokens) -> None:
    """语义四色齐全且互不相同（基线硬要求）。"""
    from icc.ui import theme

    values = [theme.token(tokens, f"color.{name}") for name in ("danger", "warning", "success", "info")]
    assert len(set(values)) == 4, f"语义四色不得重复：{values}"


def test_motion_durations_and_degrade(tokens) -> None:
    """动效四档 120/180/240/320ms；关闭动画后全部归零（等价 reduced-motion）。"""
    from icc.ui import theme

    enabled = theme.motion_durations(tokens, animations_enabled=True)
    assert [enabled[k] for k in ("duration-1", "duration-2", "duration-3", "duration-4")] == [120, 180, 240, 320]
    disabled = theme.motion_durations(tokens, animations_enabled=False)
    assert set(disabled.values()) == {0}


def test_font_stack_is_chinese_system_first(tokens) -> None:
    """字体栈落到中文系统字体，且不引联网字体。"""
    from icc.ui import theme

    sans = theme.token(tokens, "font.sans")
    assert "PingFang SC" in sans and "Microsoft YaHei" in sans
    assert "http" not in sans and "@import" not in sans


# --------------------------------------------------------------------------- 裸色值与 emoji


def test_ui_code_has_no_bare_colors() -> None:
    """界面代码除 0 / 1px / 100% 外无裸色值。"""
    offenders = []
    for path in sorted(UI_DIR.rglob("*.py")) + [PROJECT_ROOT / "scripts" / "render_theme_preview.py"]:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        hits = HEX_RE.findall(text)
        if hits:
            offenders.append((path.relative_to(PROJECT_ROOT).as_posix(), hits))
    assert not offenders, f"界面代码出现裸色值：{offenders}"


def test_no_emoji_anywhere_in_source() -> None:
    """源码中不得有 emoji 当图标（含 theme.qss 与界面代码）。"""
    offenders = []
    targets = list(UI_DIR.rglob("*.py")) + [QSS_PATH, PROJECT_ROOT / "scripts" / "render_theme_preview.py"]
    for path in targets:
        if not path.is_file():
            continue
        hits = EMOJI_RE.findall(path.read_text(encoding="utf-8"))
        if hits:
            offenders.append((path.relative_to(PROJECT_ROOT).as_posix(), sorted(set(hits))))
    assert not offenders, f"源码中出现 emoji：{offenders}"


# --------------------------------------------------------------------------- 图标


def test_icon_files_are_all_svg() -> None:
    """assets/icons 下只允许 .svg（禁 PNG 缩放、禁 emoji 文件）。"""
    files = [p for p in ICON_ROOT.rglob("*") if p.is_file() and p.suffix != ".md"]
    assert files, "图标目录为空"
    bad = [p.relative_to(PROJECT_ROOT).as_posix() for p in files if p.suffix.lower() != ".svg"]
    assert not bad, f"图标目录出现非 SVG 文件：{bad}"


def test_icon_three_sizes_present() -> None:
    """14 / 16 / 20 三档齐全，且各档图标名一致。"""
    from icc.ui import icons

    assert icons.available_sizes() == [14, 16, 20]
    base = icons.available_icons(16)
    assert len(base) >= 12, f"图标太少：{base}"
    for size in (14, 20):
        assert icons.available_icons(size) == base, f"{size}px 档图标与 16px 档不一致"


def test_icon_svg_is_parsable_and_uses_current_color() -> None:
    """SVG 结构合法且保留 currentColor（颜色由主题注入，不写死在图标里）。"""
    from icc.ui import icons

    for name in icons.available_icons(16):
        path = icons.icon_path(name, 16)
        text = path.read_text(encoding="utf-8")
        assert text.lstrip().startswith("<!--"), f"{name} 缺许可注释"
        assert "<svg" in text and "viewBox=" in text
        assert "currentColor" in text, f"{name} 应保留 currentColor"
        assert 'width="16"' in text and 'height="16"' in text


def test_icon_pixmap_renders(qtbot, tokens) -> None:
    """图标能真正渲染成非空位图（QSvgRenderer 路径可用）。"""
    from icc.ui import icons

    pixmap = icons.icon_pixmap("circle-check", 16)
    assert not pixmap.isNull()
    assert pixmap.deviceIndependentSize().width() == 16, "图标逻辑尺寸应为 16px"
    assert pixmap.devicePixelRatio() == 2, "高 DPI：按 2 倍渲染后缩放"
    image = pixmap.toImage()
    assert image.pixelColor(16, 16).alpha() > 0, "图标中心应有不透明像素"


def test_missing_icon_raises() -> None:
    """取不存在的图标要显式报错，不静默返回空图标。"""
    from icc.ui import icons

    with pytest.raises(icons.IconMissing):
        icons.icon_path("not-a-real-icon", 16)


# --------------------------------------------------------------------------- 样式可用性


def test_qss_parses_without_qt_errors(qtbot, tokens) -> None:
    """QSS 能被 Qt 完整解析：没有「无法解析样式表」类告警。"""
    from PySide6.QtCore import qInstallMessageHandler
    from PySide6.QtWidgets import QApplication

    from icc.ui import theme

    messages: list[str] = []

    def _handler(mode, context, message):
        messages.append(str(message))

    app = QApplication.instance()
    assert app is not None, "需要先有 QApplication（pytest-qt 的 qtbot 夹具负责创建）"
    previous = qInstallMessageHandler(_handler)
    try:
        theme.apply_theme(app, tokens)
    finally:
        qInstallMessageHandler(previous)

    bad = [m for m in messages if "Could not parse" in m or "Unknown property" in m or "not a valid" in m]
    assert not bad, f"QSS 解析告警：{bad}"
