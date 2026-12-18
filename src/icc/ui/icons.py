"""图标层：Lucide SVG（ISC 许可）按 14 / 16 / 20 三档取用。

规矩：

* 图标一律来自 ``assets/icons/<尺寸>/<名称>.svg``，不用 PNG 缩放、不用 emoji；
* SVG 里的 ``currentColor`` 由本模块按当前主题令牌替换成实际颜色
  （Qt 的 SVG 渲染器不解析 currentColor）；
* 颜色取自 ``design-system/tokens.json``，本模块不写死任何色值。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

from . import theme

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ICON_ROOT = PROJECT_ROOT / "assets" / "icons"
ICON_SIZES = (14, 16, 20)
DEFAULT_SIZE = 16
DEFAULT_COLOR_TOKEN = "color.text"


class IconMissing(FileNotFoundError):
    """图标不存在。"""


def available_sizes() -> List[int]:
    """已落盘的三档尺寸。"""
    return [size for size in ICON_SIZES if (ICON_ROOT / str(size)).is_dir()]


def available_icons(size: int = DEFAULT_SIZE) -> List[str]:
    """某一档下可用的图标名（按文件名排序）。"""
    folder = ICON_ROOT / str(size)
    if not folder.is_dir():
        return []
    return sorted(p.stem for p in folder.glob("*.svg"))


def icon_path(name: str, size: int = DEFAULT_SIZE) -> Path:
    """图标文件路径；不存在即抛 :class:`IconMissing`。"""
    if size not in ICON_SIZES:
        raise IconMissing(f"图标尺寸只支持 {ICON_SIZES}，收到 {size}")
    path = ICON_ROOT / str(size) / f"{name}.svg"
    if not path.is_file():
        raise IconMissing(f"缺少图标文件：{path.relative_to(PROJECT_ROOT)}")
    return path


@lru_cache(maxsize=256)
def _svg_source(name: str, size: int) -> str:
    return icon_path(name, size).read_text(encoding="utf-8")


@lru_cache(maxsize=256)
def _tinted(name: str, size: int, color: str) -> str:
    """把 currentColor 换成实际颜色（Qt 不解析 currentColor）。"""
    return _svg_source(name, size).replace("currentColor", color)


def resolve_color(color: Optional[str] = None, token_path: str = DEFAULT_COLOR_TOKEN) -> str:
    """取颜色：显式传入优先，否则按令牌路径取（默认正文色）。"""
    if color:
        return color
    tokens = theme.load_tokens()
    return theme.token(tokens, token_path)


def icon_pixmap(name: str, size: int = DEFAULT_SIZE, color: Optional[str] = None):
    """把图标渲染成 :class:`QPixmap`（需先有 QApplication）。"""
    from PySide6.QtCore import QByteArray, QRectF
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(QByteArray(_tinted(name, size, resolve_color(color)).encode("utf-8")))
    if not renderer.isValid():
        raise IconMissing(f"图标无法解析：{name}（{size}px）")
    ratio = 2  # 高 DPI：按 2 倍渲染，缩放后仍清晰
    pixmap = QPixmap(size * ratio, size * ratio)
    pixmap.fill(Qt_transparent())
    painter = QPainter(pixmap)
    renderer.render(painter, QRectF(0, 0, size * ratio, size * ratio))
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def icon(name: str, size: int = DEFAULT_SIZE, color: Optional[str] = None):
    """把图标包成 :class:`QIcon`（按钮 / 菜单项用）。"""
    from PySide6.QtGui import QIcon

    return QIcon(icon_pixmap(name, size, color))


def Qt_transparent():
    """透明填充色（单独抽出便于 mock 与单测）。"""
    from PySide6.QtGui import QColor

    return QColor(0, 0, 0, 0)


def icon_inventory() -> Dict[int, List[str]]:
    """各尺寸下的图标清单（供自检与文档生成）。"""
    return {size: available_icons(size) for size in available_sizes()}
