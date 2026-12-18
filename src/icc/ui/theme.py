"""令牌 → theme.qss 生成器。

Qt 样式表不支持 CSS 变量，也不支持 box-shadow。因此本项目把
``design-system/tokens.json`` 作为唯一真源，由本模块在运行时把令牌注入
QSS 模板，生成 ``theme.qss``。

改令牌的正确顺序：

1. 编辑 ``design-system/tokens.json``（颜色 / 字号 / 间距 / 圆角 / 动效时长）
2. 重跑 ``python3 -m icc.ui.theme --write`` 重新生成 ``theme.qss`` 与 ``design-system/tokens.css``
3. ``pytest tests/test_theme.py`` 复核

硬约束见 ``uis/UI_BASELINE.md``：令牌先行、一屏一个主角、七态齐备。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping

PROJECT_ROOT = Path(__file__).resolve().parents[3]
TOKENS_PATH = PROJECT_ROOT / "design-system" / "tokens.json"
QSS_PATH = PROJECT_ROOT / "theme.qss"
CSS_PATH = PROJECT_ROOT / "design-system" / "tokens.css"

_PLACEHOLDER_RE = re.compile(r"@([A-Za-z0-9_.\-]+)@")


# --------------------------------------------------------------------------- 令牌读取


def load_tokens(path: Path | str | None = None) -> Dict[str, Any]:
    """读取令牌文件；缺文件时抛错，不静默回退到内置默认值。"""
    p = Path(path) if path else TOKENS_PATH
    if not p.is_file():
        raise FileNotFoundError(f"找不到令牌文件：{p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"令牌文件结构非法（应为对象）：{p}")
    return data


def _leaf_values(node: Any, prefix: str = "") -> Dict[str, str]:
    """把嵌套令牌摊平成 ``路径 -> 原始 $value``。"""
    out: Dict[str, str] = {}
    if not isinstance(node, dict):
        return out
    if "$value" in node:
        out[prefix] = node["$value"]
    for key, child in node.items():
        if key.startswith("$"):
            continue
        out.update(_leaf_values(child, f"{prefix}.{key}" if prefix else key))
    return out


def _resolve_refs(raw: Mapping[str, str]) -> Dict[str, str]:
    """解析 ``{color.primary}`` 形式的内部引用（引用可嵌套）。"""
    resolved: Dict[str, str] = {}
    for key, value in raw.items():
        seen = set()
        current = value
        while isinstance(current, str) and current.startswith("{") and current.endswith("}"):
            ref = current[1:-1]
            if ref in seen:
                raise ValueError(f"令牌引用成环：{key} -> {ref}")
            seen.add(ref)
            if ref not in raw:
                raise KeyError(f"令牌 {key} 引用了不存在的令牌：{ref}")
            current = raw[ref]
        resolved[key] = current
    return resolved


def flatten(tokens: Mapping[str, Any]) -> Dict[str, str]:
    """摊平并解析引用后的令牌表（``color.primary`` -> 主色取值）。"""
    raw = _leaf_values(tokens)
    return _resolve_refs(raw)


def token(tokens: Mapping[str, Any], path: str) -> str:
    """按路径取令牌值；取不到即抛错（不返回默认值，避免静默跑偏）。"""
    flat = flatten(tokens)
    if path not in flat:
        raise KeyError(f"令牌不存在：{path}")
    return flat[path]


# --------------------------------------------------------------------------- 主题应用


def base_font(tokens: Mapping[str, Any]):
    """按令牌构造界面基准字体（中文系统字体栈 + 14px 基数）。"""
    from PySide6.QtGui import QFont

    family = token(tokens, "font.sans").split(",")[0].strip().strip('"')
    size_px = int(re.sub(r"[^0-9]", "", token(tokens, "font-size.base")))
    font = QFont(family)
    font.setPixelSize(size_px)
    font.setWeight(QFont.Weight.Normal)
    return font


def tabular_font(tokens: Mapping[str, Any] | None = None, size_px: int = 13):
    """数值列字体：等宽数字（tabular-nums）。

    QSS 不支持 ``font-variant-numeric``，故用 OpenType 特性 ``tnum`` 落地。
    """
    from PySide6.QtGui import QFont

    if tokens is None:
        tokens = load_tokens()
    family = token(tokens, "font.mono").split(",")[0].strip().strip('"')
    font = QFont(family)
    font.setPixelSize(size_px)
    tag_cls = getattr(QFont, "Tag", None)
    if tag_cls is None:  # pragma: no cover - 老版本 Qt 无 Tag 枚举
        font.setStyleHint(QFont.StyleHint.TypeWriter)
        return font
    try:  # Qt 6.7+ 支持 OpenType 特性；字符串重载在部分版本不收，改走枚举形式
        font.setFeature(tag_cls("tnum"), 1)
    except (ValueError, TypeError):  # pragma: no cover - 退化为等宽字体
        font.setStyleHint(QFont.StyleHint.TypeWriter)
    return font


def motion_durations(
    tokens: Mapping[str, Any], animations_enabled: bool = True
) -> Dict[str, int]:
    """动效时长（毫秒）。关闭动画时全部归零 —— 等价 prefers-reduced-motion 降级。"""
    out: Dict[str, int] = {}
    for key in ("duration-1", "duration-2", "duration-3", "duration-4"):
        ms = int(re.sub(r"[^0-9]", "", token(tokens, f"motion.{key}")))
        out[key] = ms if animations_enabled else 0
    return out


# --------------------------------------------------------------------------- QSS 生成

QSS_TEMPLATE = r"""
/* 住院费用医嘱核查系统 · theme.qss
 *
 * 生成物：勿手改。改令牌请编辑 design-system/tokens.json 后重跑
 *     python3 -m icc.ui.theme --write
 * 硬约束：uis/UI_BASELINE.md（令牌先行 / 一屏一个主角 / 七态齐备）
 *
 * QSS 的三条限制与本文件的对应做法：
 *   · QSS 无 CSS 变量 → 所有取值由 theme.py 从 tokens.json 注入，无裸色值
 *   · QSS 无 box-shadow → 层级用「1px hairline + surface 底色」表达
 *   · QSS 无 outline 属性 → 焦点环用 2px ring 边框表达
 *   · QSS 无 tabular-nums → 数值列用 theme.tabular_font()（OpenType tnum）
 *   · QSS 无媒体查询 → 动效降级由「关闭动画」开关把 motion 时长令牌整体置 0，
 *     等价 prefers-reduced-motion
 */

/* ---------------------------------------------------------------- 基础 */
QWidget {
    font-family: @font.sans@;
    font-size: @font-size.base@;
    color: @color.text@;
    background-color: @color.background@;
}

QMainWindow {
    background-color: @color.background@;
}

QLabel {
    background: transparent;
    color: @color.text@;
}

QLabel[role="title"] {
    font-size: @font-size.xl@;
    font-weight: @font-weight.semibold@;
    color: @color.text@;
}

QLabel[role="subtitle"] {
    font-size: @font-size.lg@;
    font-weight: @font-weight.medium@;
    color: @color.text@;
}

QLabel[role="caption"] {
    font-size: @font-size.xs@;
    color: @color.text-muted@;
}

QLabel[role="numeric"] {
    font-size: @font-size.xl@;
    font-weight: @font-weight.semibold@;
    color: @color.text@;
}

QLabel[role="error"] {
    font-size: @font-size.xs@;
    color: @color.danger@;
}

QLabel[role="warning"] {
    font-size: @font-size.xs@;
    color: @color.warning@;
}

QLabel[role="success"] {
    font-size: @font-size.xs@;
    color: @color.success@;
}

QLabel[role="info"] {
    font-size: @font-size.xs@;
    color: @color.info@;
}

QFrame[role="card"] {
    background-color: @color.surface@;
    border: 1px solid @color.border@;
    border-radius: @radius.md@;
}

QFrame[role="divider"] {
    background-color: @color.border@;
    max-height: 1px;
    border: none;
}

/* ---------------------------------------------------------------- 按钮 */
QPushButton {
    background-color: @color.surface@;
    color: @color.text@;
    border: 1px solid @color.border-strong@;
    border-radius: @radius.md@;
    padding: @control.padding-y@ @control.padding-x@;
    min-height: @control.height-md@;
    font-weight: @font-weight.medium@;
}

QPushButton:hover {
    background-color: @color.row-hover@;
    border-color: @color.primary@;
}

QPushButton:pressed {
    background-color: @color.surface-sunken@;
    border-color: @color.primary-pressed@;
}

QPushButton:focus {
    border: 2px solid @color.ring@;
    padding: @control.padding-y@ @control.padding-x@;
}

QPushButton:disabled {
    background-color: @color.surface-muted@;
    color: @color.text-placeholder@;
    border-color: @color.border@;
}

QPushButton[variant="primary"] {
    background-color: @color.primary@;
    color: @color.on-primary@;
    border: 1px solid @color.primary@;
}

QPushButton[variant="primary"]:hover {
    background-color: @color.primary-hover@;
    border-color: @color.primary-hover@;
}

QPushButton[variant="primary"]:pressed {
    background-color: @color.primary-pressed@;
    border-color: @color.primary-pressed@;
}

QPushButton[variant="primary"]:disabled {
    background-color: @color.surface-muted@;
    color: @color.text-placeholder@;
    border-color: @color.border@;
}

QPushButton[variant="secondary"] {
    background-color: @color.surface@;
    color: @color.primary@;
    border: 1px solid @color.primary@;
}

QPushButton[variant="secondary"]:hover {
    background-color: @color.primary-muted@;
}

QPushButton[variant="danger"] {
    background-color: @color.danger@;
    color: @color.on-danger@;
    border: 1px solid @color.danger@;
}

QPushButton[variant="danger"]:hover {
    background-color: @color.danger-muted@;
    color: @color.danger@;
}

QPushButton[variant="ghost"] {
    background: transparent;
    border: 1px solid transparent;
    color: @color.text-muted@;
}

QPushButton[variant="ghost"]:hover {
    background-color: @color.row-hover@;
    color: @color.text@;
}

QPushButton[size="sm"] {
    min-height: @control.height-sm@;
    padding: @space.1@ @space.3@;
    font-size: @font-size.sm@;
}

QPushButton[size="lg"] {
    min-height: @control.height-lg@;
    padding: @space.2@ @space.5@;
    font-size: @font-size.lg@;
}

QToolButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: @radius.sm@;
    padding: @space.1@;
}

QToolButton:hover {
    background-color: @color.row-hover@;
    border-color: @color.border@;
}

QToolButton:pressed {
    background-color: @color.surface-sunken@;
}

QToolButton:focus {
    border: 2px solid @color.ring@;
}

QToolButton:disabled {
    color: @color.text-placeholder@;
}

/* ---------------------------------------------------------------- 输入 */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit {
    background-color: @color.surface@;
    color: @color.text@;
    border: 1px solid @color.border-strong@;
    border-radius: @radius.md@;
    padding: @space.1@ @space.2@;
    min-height: @control.height-md@;
    selection-background-color: @color.primary@;
    selection-color: @color.on-primary@;
}

QLineEdit:hover, QPlainTextEdit:hover, QTextEdit:hover {
    border-color: @color.primary@;
}

QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border: 2px solid @color.ring@;
}

QLineEdit:disabled, QPlainTextEdit:disabled, QTextEdit:disabled {
    background-color: @color.surface-muted@;
    color: @color.text-placeholder@;
    border-color: @color.border@;
}

QLineEdit[state="error"], QPlainTextEdit[state="error"], QTextEdit[state="error"] {
    border: 2px solid @color.danger@;
}

QComboBox {
    background-color: @color.surface@;
    color: @color.text@;
    border: 1px solid @color.border-strong@;
    border-radius: @radius.md@;
    padding: @space.1@ @space.2@;
    min-height: @control.height-md@;
}

QComboBox:hover {
    border-color: @color.primary@;
}

QComboBox:focus {
    border: 2px solid @color.ring@;
}

QComboBox:disabled {
    background-color: @color.surface-muted@;
    color: @color.text-placeholder@;
}

QComboBox::drop-down {
    border: none;
    width: @space.6@;
}

QComboBox QAbstractItemView {
    background-color: @color.surface@;
    border: 1px solid @color.border-strong@;
    border-radius: @radius.sm@;
    selection-background-color: @color.primary@;
    selection-color: @color.on-primary@;
    outline: none;
}

QCheckBox, QRadioButton {
    spacing: @space.2@;
    color: @color.text@;
    background: transparent;
}

QCheckBox:focus, QRadioButton:focus {
    color: @color.ring@;
}

QCheckBox:disabled, QRadioButton:disabled {
    color: @color.text-placeholder@;
}

QCheckBox::indicator, QRadioButton::indicator {
    width: @space.4@;
    height: @space.4@;
    border: 1px solid @color.border-strong@;
    background-color: @color.surface@;
}

QCheckBox::indicator {
    border-radius: @radius.sm@;
}

QRadioButton::indicator {
    border-radius: @radius.pill@;
}

QCheckBox::indicator:hover, QRadioButton::indicator:hover {
    border-color: @color.primary@;
}

QCheckBox::indicator:checked, QRadioButton::indicator:checked {
    background-color: @color.primary@;
    border-color: @color.primary@;
}

/* ---------------------------------------------------------------- 表格 */
QTableView, QTreeView, QListView {
    background-color: @color.surface@;
    alternate-background-color: @color.row-striped@;
    border: 1px solid @color.border@;
    border-radius: @radius.md@;
    gridline-color: @color.border@;
    selection-background-color: @color.row-selected@;
    selection-color: @color.text@;
    outline: none;
}

QTableView::item, QTreeView::item, QListView::item {
    padding: @space.1@ @table.cell-padding-x@;
    border: none;
}

QTableView::item:hover, QTreeView::item:hover, QListView::item:hover {
    background-color: @color.row-hover@;
}

QTableView::item:selected, QTreeView::item:selected, QListView::item:selected {
    background-color: @color.row-selected@;
    color: @color.text@;
}

QTableView:focus {
    border: 2px solid @color.ring@;
}

QHeaderView {
    background-color: @color.surface-muted@;
}

QHeaderView::section {
    background-color: @color.surface-muted@;
    color: @color.text-muted@;
    font-size: @font-size.xs@;
    font-weight: @font-weight.medium@;
    padding: @space.2@ @table.cell-padding-x@;
    border: none;
    border-right: 1px solid @color.border@;
    border-bottom: 1px solid @color.border@;
}

QHeaderView::section:last {
    border-right: none;
}

QTableCornerButton::section {
    background-color: @color.surface-muted@;
    border: none;
}

/* ---------------------------------------------------------------- 滚动条 */
QScrollBar:vertical {
    background: transparent;
    width: @space.3@;
    margin: 0;
}

QScrollBar::handle:vertical {
    background: @color.border-strong@;
    border-radius: @radius.pill@;
    min-height: @space.6@;
}

QScrollBar::handle:vertical:hover {
    background: @color.text-placeholder@;
}

QScrollBar:horizontal {
    background: transparent;
    height: @space.3@;
    margin: 0;
}

QScrollBar::handle:horizontal {
    background: @color.border-strong@;
    border-radius: @radius.pill@;
    min-width: @space.6@;
}

QScrollBar::handle:horizontal:hover {
    background: @color.text-placeholder@;
}

QScrollBar::add-line, QScrollBar::sub-line {
    height: 0;
    width: 0;
}

QScrollBar::add-page, QScrollBar::sub-page {
    background: transparent;
}

/* ---------------------------------------------------------------- 标签页 */
QTabWidget::pane {
    border: 1px solid @color.border@;
    border-radius: @radius.md@;
    background-color: @color.surface@;
    top: -1px;
}

QTabBar {
    qproperty-drawBase: 0;
    background: transparent;
}

QTabBar::tab {
    background: transparent;
    color: @color.text-muted@;
    padding: @space.2@ @space.4@;
    margin-right: @space.1@;
    border: 1px solid transparent;
    border-bottom: 2px solid transparent;
    font-weight: @font-weight.medium@;
}

QTabBar::tab:hover {
    color: @color.text@;
    background-color: @color.row-hover@;
    border-radius: @radius.sm@;
}

QTabBar::tab:selected {
    color: @color.primary@;
    border-bottom: 2px solid @color.primary@;
}

QTabBar::tab:focus {
    border: 2px solid @color.ring@;
}

QTabBar::tab:disabled {
    color: @color.text-placeholder@;
}

/* ---------------------------------------------------------------- 提示 / 状态 */
QToolTip {
    background-color: @color.text@;
    color: @color.text-on-dark@;
    border: 1px solid @color.text@;
    border-radius: @radius.sm@;
    padding: @space.2@ @space.3@;
}

QStatusBar {
    background-color: @color.surface-muted@;
    color: @color.text-muted@;
    border-top: 1px solid @color.border@;
    font-size: @font-size.xs@;
}

QStatusBar::item {
    border: none;
}

QProgressBar {
    background-color: @color.surface-muted@;
    border: 1px solid @color.border@;
    border-radius: @radius.pill@;
    color: @color.text-muted@;
    font-size: @font-size.xs@;
    text-align: center;
    min-height: @control.height-sm@;
    max-height: @control.height-sm@;
}

QProgressBar::chunk {
    background-color: @color.primary@;
    border-radius: @radius.pill@;
}

QProgressBar[state="loading"]::chunk {
    background-color: @color.info@;
}

QProgressBar[state="error"]::chunk {
    background-color: @color.danger@;
}

QProgressBar[variant="line"] {
    min-height: @space.2@;
    max-height: @space.2@;
    border: none;
    background-color: @color.surface-sunken@;
}

QGroupBox {
    border: 1px solid @color.border@;
    border-radius: @radius.md@;
    margin-top: @space.4@;
    padding: @space.3@;
    font-weight: @font-weight.medium@;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: @space.3@;
    padding: 0 @space.1@;
    color: @color.text-muted@;
    font-size: @font-size.xs@;
}

/* ---------------------------------------------------------------- 弹层 */
QDialog {
    background-color: @color.background@;
}

QDialog QLabel {
    color: @color.text@;
}

QMenu, QMenuBar {
    background-color: @color.surface@;
    border: 1px solid @color.border-strong@;
    border-radius: @radius.md@;
    padding: @space.1@;
}

QMenu::item {
    padding: @space.2@ @space.3@;
    border-radius: @radius.sm@;
    color: @color.text@;
}

QMenu::item:selected {
    background-color: @color.row-hover@;
    color: @color.text@;
}

QMenu::item:disabled {
    color: @color.text-placeholder@;
}

QMenu::separator {
    height: 1px;
    background: @color.border@;
    margin: @space.1@ @space.2@;
}

QMenuBar::item {
    padding: @space.1@ @space.2@;
    background: transparent;
    border-radius: @radius.sm@;
}

QMenuBar::item:selected {
    background-color: @color.row-hover@;
}

QMenuBar::item:pressed {
    background-color: @color.surface-sunken@;
}

/* ---------------------------------------------------------------- 容器与状态 */
QSplitter::handle {
    background-color: @color.border@;
}

QSplitter::handle:horizontal {
    width: 1px;
}

QSplitter::handle:vertical {
    height: 1px;
}

QSplitter::handle:hover {
    background-color: @color.primary@;
}

QWidget[state="loading"] {
    background-color: @color.surface-muted@;
    border: 1px dashed @color.border-strong@;
    border-radius: @radius.md@;
    color: @color.text-muted@;
}

QWidget[state="empty"] {
    background-color: @color.surface@;
    border: 1px dashed @color.border-strong@;
    border-radius: @radius.md@;
    color: @color.text-muted@;
}

QWidget[state="error"] {
    background-color: @color.danger-muted@;
    border: 1px solid @color.danger@;
    border-radius: @radius.md@;
    color: @color.danger@;
}

QWidget[state="warning"] {
    background-color: @color.warning-muted@;
    border: 1px solid @color.warning@;
    border-radius: @radius.md@;
    color: @color.warning@;
}

QWidget[state="success"] {
    background-color: @color.success-muted@;
    border: 1px solid @color.success@;
    border-radius: @radius.md@;
    color: @color.success@;
}

QWidget[state="disabled"] {
    color: @color.text-placeholder@;
    background-color: @color.surface-muted@;
}
"""

CSS_TEMPLATE = """/* 设计令牌 · CSS 视图（由 design-system/tokens.json 生成，勿手改）。
 * 与 theme.qss 同源；Web 端若需复用本套令牌，引用本文件即可。 */
:root {
@@css_vars@@
}
"""


def render_qss(tokens: Mapping[str, Any], template: str = QSS_TEMPLATE) -> str:
    """把模板里的 ``@token.path@`` 占位符替换成令牌值。"""
    flat = flatten(tokens)
    missing: list[str] = []

    def _sub(match: re.Match[str]) -> str:
        path = match.group(1)
        if path not in flat:
            missing.append(path)
            return match.group(0)
        return str(flat[path])

    out = _PLACEHOLDER_RE.sub(_sub, template)
    if missing:
        raise KeyError("QSS 模板引用了不存在的令牌：" + ", ".join(sorted(set(missing))))
    return out.lstrip("\n")


def render_css(tokens: Mapping[str, Any]) -> str:
    """导出 CSS 视图（``--color-primary`` 形式），供文档与 Web 复用。"""
    flat = flatten(tokens)
    lines = []
    for path, value in flat.items():
        if path.startswith("elevation.") or path.startswith("meta."):
            continue
        name = "--" + path.replace(".", "-")
        lines.append(f"    {name}: {value};")
    return CSS_TEMPLATE.replace("@@css_vars@@", "\n".join(lines))


def write_qss(tokens: Mapping[str, Any] | None = None, path: Path | str | None = None) -> Path:
    """生成并落盘 theme.qss（以及 design-system/tokens.css）。"""
    if tokens is None:
        tokens = load_tokens()
    qss_path = Path(path) if path else QSS_PATH
    qss_path.parent.mkdir(parents=True, exist_ok=True)
    qss_path.write_text(render_qss(tokens), encoding="utf-8")
    CSS_PATH.parent.mkdir(parents=True, exist_ok=True)
    CSS_PATH.write_text(render_css(tokens), encoding="utf-8")
    return qss_path


def apply_theme(app, tokens: Mapping[str, Any] | None = None) -> str:
    """把主题挂到 QApplication 上（返回注入的 QSS 文本，便于自检）。"""
    if tokens is None:
        tokens = load_tokens()
    qss = render_qss(tokens)
    app.setStyleSheet(qss)
    app.setFont(base_font(tokens))
    return qss


def qss_color_values(qss: str) -> Iterable[str]:
    """取出 QSS 里出现的全部色值（供一致性自检）。"""
    for match in re.finditer(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgba?\([^)]*\)", qss):
        yield match.group(0).upper()


def _main() -> int:  # pragma: no cover - 命令行入口
    import argparse

    parser = argparse.ArgumentParser(description="由 design-system/tokens.json 生成 theme.qss")
    parser.add_argument("--write", action="store_true", help="写入 theme.qss 与 design-system/tokens.css")
    parser.add_argument("--print", dest="show", action="store_true", help="打印 QSS 到标准输出")
    args = parser.parse_args()

    tokens = load_tokens()
    if args.write:
        path = write_qss(tokens)
        print(f"已生成 {path}")
        print(f"已生成 {CSS_PATH}")
    elif args.show:
        print(render_qss(tokens))
    else:
        parser.print_help()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(_main())
