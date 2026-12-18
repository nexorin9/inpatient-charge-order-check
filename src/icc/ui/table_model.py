"""差异表格的数据模型（QAbstractTableModel 自绘，禁 QTableWidget）。

列序固定，与导出列序、spec.md §2 一致：

    费用行号 / 住院流水号 / 项目 / 金额 / 差异类别 / 责任岗位 / 严重度 / 依据条款号 / 状态

本模块只负责「一行 → 一格」的自绘与取数，**不接判定引擎**：取数在
``icc.adapters``、判定在 ``icc.rules``，由后续任务接线。金额列右对齐并用等宽
数字（tabular-nums），严重度列的语义色取自令牌，代码内不写裸色值。
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Optional, Sequence

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt

from . import theme

#: 列定义：键 / 表头 / 对齐方式 / 默认列宽（px）/ 是否等宽数字 / 是否伸缩列。
@dataclass(frozen=True)
class Column:
    key: str
    header: str
    align: str = "left"
    width: int = 120
    numeric: bool = False
    stretch: bool = False


COLUMNS: Sequence[Column] = (
    Column("charge_no", "费用行号", "left", 118, True),
    Column("encounter_no", "住院流水号", "left", 118, True),
    Column("item_name", "项目", "left", 150, False, True),
    Column("amount", "金额", "right", 80, True),
    Column("label", "差异类别", "left", 158, False),
    Column("owner_role", "责任岗位", "left", 130, False),
    Column("severity", "严重度", "left", 100, False),
    Column("basis_ref", "依据条款号", "left", 116, True),
    Column("state", "状态", "left", 72, False),
)

#: 列键顺序（自检与导出对齐用）。
COLUMN_KEYS: Sequence[str] = tuple(c.key for c in COLUMNS)

#: 表头顺序（自检用）。
COLUMN_HEADERS: Sequence[str] = tuple(c.header for c in COLUMNS)

#: 严重度 → 令牌路径（语义色，不写死色值）。
SEVERITY_TOKENS: Dict[str, str] = {
    "error": "color.danger",
    "warning": "color.warning",
}

#: 严重度显示文案（与结算清单导出的口径一致：大写 ERROR / WARNING）。
SEVERITY_LABELS: Dict[str, str] = {
    "error": "ERROR",
    "warning": "WARNING",
}

#: 金额小数位（导出与显示一致）。
AMOUNT_DECIMALS = 2

#: 超过该行数启用虚拟滚动（分页暴露，不一次性把全部行塞给视图）。
VIRTUAL_SCROLL_THRESHOLD = 200
PAGE_SIZE = 100


def format_amount(value: Any) -> str:
    """金额统一两位小数；Decimal 优先，禁止 float 累加带来的误差。"""
    if value is None or value == "":
        return ""
    if isinstance(value, Decimal):
        return f"{value.quantize(Decimal('0.01'))}"
    try:
        return f"{Decimal(str(value)).quantize(Decimal('0.01'))}"
    except (InvalidOperation, ValueError, TypeError):
        return str(value)


class ChargeFindingTableModel(QAbstractTableModel):
    """差异清单的表格模型。

    行数据用 ``dict`` 承载（键取自 :data:`COLUMN_KEYS`），缺失字段显示空串而不是
    报错——显示层不该把取数问题放大成崩溃；取数侧的缺列错误由适配层负责。
    """

    def __init__(self, rows: Optional[Iterable[Dict[str, Any]]] = None, parent=None) -> None:
        super().__init__(parent)
        self._rows: List[Dict[str, Any]] = []
        self._tokens: Dict[str, Any] = theme.load_tokens()
        self._visible_rows = 0
        if rows:
            self.set_rows(rows)

    # ---------------------------------------------------------------- 数据

    def rows(self) -> List[Dict[str, Any]]:
        """当前行数据副本（供导出与自检）。"""
        return [dict(r) for r in self._rows]

    def set_rows(self, rows: Iterable[Dict[str, Any]]) -> None:
        """整表替换（后续任务由取数层调用）。

        大表（>200 行）只先暴露一页，其余随视图滚动通过 canFetchMore/fetchMore
        逐页放出——初始不把全部行交给视图，避免几千行一次性布局。
        """
        self.beginResetModel()
        self._rows = [dict(r) for r in rows]
        self._visible_rows = (
            PAGE_SIZE if self.virtual_scroll_enabled() else len(self._rows)
        )
        self.endResetModel()

    def virtual_scroll_enabled(self) -> bool:
        return len(self._rows) > VIRTUAL_SCROLL_THRESHOLD

    def canFetchMore(self, parent: QModelIndex = QModelIndex()) -> bool:  # noqa: N802
        return self.virtual_scroll_enabled() and self._visible_rows < len(self._rows)

    def fetchMore(self, parent: QModelIndex = QModelIndex()) -> None:  # noqa: N802
        if not self.canFetchMore(parent):
            return
        start = self._visible_rows
        end = min(start + PAGE_SIZE, len(self._rows))
        self.beginInsertRows(parent, start, end - 1)
        self._visible_rows = end
        self.endInsertRows()

    def loaded_row_count(self) -> int:
        """已暴露给视图的行数（自检：初始 < 总数）。"""
        return self._visible_rows

    def row_at(self, row: int) -> Dict[str, Any]:
        """取某行的数据副本。"""
        return dict(self._rows[row])

    # ---------------------------------------------------------------- QAbstractTableModel

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else self._visible_rows

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(COLUMNS)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or not (0 <= index.row() < len(self._rows)):
            return None
        column = COLUMNS[index.column()]
        raw = self._rows[index.row()].get(column.key, "")

        if role == Qt.ItemDataRole.DisplayRole:
            if column.key == "amount":
                return format_amount(raw)
            if column.key == "severity":
                return SEVERITY_LABELS.get(str(raw).strip().lower(), str(raw))
            return "" if raw is None else str(raw)

        if role == Qt.ItemDataRole.TextAlignmentRole:
            horizontal = (
                Qt.AlignmentFlag.AlignRight
                if column.align == "right"
                else Qt.AlignmentFlag.AlignLeft
            )
            return int(horizontal | Qt.AlignmentFlag.AlignVCenter)

        if role == Qt.ItemDataRole.FontRole:
            if column.numeric:
                return theme.tabular_font(self._tokens)
            return theme.base_font(self._tokens)

        if role == Qt.ItemDataRole.ForegroundRole:
            severity = str(raw).strip().lower()
            token_path = SEVERITY_TOKENS.get(severity)
            if token_path:
                from PySide6.QtGui import QBrush, QColor

                return QBrush(QColor(theme.token(self._tokens, token_path)))
            return None

        if role == Qt.ItemDataRole.ToolTipRole:
            return "" if raw is None else str(raw)

        return None

    def headerData(  # noqa: N802
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if Qt.Orientation(orientation) != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            if 0 <= section < len(COLUMNS):
                return COLUMNS[section].header
            return None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            column = COLUMNS[section]
            horizontal = (
                Qt.AlignmentFlag.AlignRight
                if column.align == "right"
                else Qt.AlignmentFlag.AlignLeft
            )
            return int(horizontal | Qt.AlignmentFlag.AlignVCenter)
        return None
