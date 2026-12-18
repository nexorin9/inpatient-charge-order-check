"""文件投递取数：把投递目录里的费用明细（CSV / Excel）收敂成统一内部记录。

院内最现实的入站形态：医保导出 xlsx、科室手工台账 csv。本层的难点不是解析，
而是**结构坑与编码坑**：

- **多表头**：导出文件前面常有标题行与汇总行，表头行在第几行不固定——按
  「含全部必需列名的行」定位，不按行号猜。
- **合并单元格**：Excel 里合并的住院流水号 / 入院时间 / 出院时间在 CSV 里表现为
  后续行留空，按列向下填充。
- **空行与脏行**：跳过并计数，不静默丢弃；脏行带原因进批次摘要。
- **缺列**：表头缺必需列 → 显式报 ``COLUMN_MISSING`` 并报出缺哪几列。
- **编码**：GB18030 / GBK / UTF-8 三路探测；判不出 → 显式报错，不静默替换字符。
- **超长字段与生僻字**：原样保留，不截断。
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..models.charge import MissingRequiredField, NormalizedChargeRecord
from .errors import ChargeAdapterError, ErrorCode
from .sources import ChargeSource, decode_text, normalize_source

#: 导出列名 → 内部字段名。
COLUMN_FIELD_MAP: dict[str, str] = {
    "住院流水号": "encounter_no",
    "费用行号": "charge_no",
    "医嘱号": "order_no",
    "执行记录号": "execution_no",
    "项目编码": "item_code",
    "项目名称": "item_name",
    "费用分类": "class_code",
    "金额": "amount",
    "费用发生时间": "charge_time",
    "是否按日计费": "daily_flag",
    "是否目录内": "is_in_catalog",
    "政府最高指导价": "guide_price",
    "医嘱状态": "order_status",
    "医嘱开立时间": "order_start",
    "医嘱停嘱时间": "order_stop",
    "执行时间": "execution_time",
    "入院时间": "admittime",
    "出院时间": "dischtime",
    "结算期间": "settlement_period",
}

#: 表头必须出现的列（缺任一列即整份文件不可用）。
REQUIRED_COLUMNS: tuple[str, ...] = (
    "住院流水号",
    "费用行号",
    "项目编码",
    "项目名称",
    "费用分类",
    "金额",
    "费用发生时间",
    "是否按日计费",
    "是否目录内",
    "入院时间",
    "出院时间",
    "结算期间",
)

#: 合并单元格向下填充的列（其余列留空即表示「没有」，不可填充）。
FILL_DOWN_COLUMNS: tuple[str, ...] = ("住院流水号", "入院时间", "出院时间")

#: 内部字段 → 导出列名（报错时把列名报给人看）。
FIELD_COLUMN_MAP: dict[str, str] = {v: k for k, v in COLUMN_FIELD_MAP.items()}

_DATE_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d")
_TRUE_TOKENS = {"是", "1", "true", "Y", "y", "TRUE", "True"}
_FALSE_TOKENS = {"否", "0", "false", "N", "n", "FALSE", "False"}


@dataclass
class SkippedRow:
    """被跳过的一行及其原因（不静默丢弃）。"""

    source_file: str
    line_no: int
    reason: str


@dataclass
class ChargeBatch:
    """一次取数的产出。"""

    records: list[NormalizedChargeRecord] = field(default_factory=list)
    skipped: list[SkippedRow] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    encodings: dict[str, str] = field(default_factory=dict)

    @property
    def skipped_count(self) -> int:
        return len(self.skipped)


def _parse_bool(text: str, column: str, source: str, line_no: int) -> bool:
    token = text.strip()
    if token in _TRUE_TOKENS:
        return True
    if token in _FALSE_TOKENS:
        return False
    raise ValueError(f"「{column}」取值无法判定为是 / 否：{text!r}")


def _parse_datetime(text: str, column: str) -> datetime:
    token = text.strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(token, fmt)
        except ValueError:
            continue
    raise ValueError(f"「{column}」时间格式无法解析：{text!r}")


def _parse_decimal(text: str, column: str) -> Decimal:
    token = text.strip().replace(",", "")
    if not token:
        raise ValueError(f"「{column}」为空")
    try:
        return Decimal(token)
    except InvalidOperation as exc:
        raise ValueError(f"「{column}」金额无法解析：{text!r}") from exc


def _read_csv_rows(source: ChargeSource) -> tuple[list[list[str]], str]:
    text, encoding = decode_text(source.read())
    reader = csv.reader(text.splitlines())
    return [row for row in reader], encoding


def _read_excel_rows(source: ChargeSource) -> list[list[str]]:
    from openpyxl import load_workbook

    from .sources import FileBytesSource

    path = source.filename
    if path is None:
        raise ChargeAdapterError(
            code=ErrorCode.COLUMN_MISSING,
            detail="Excel 来源缺少文件名，无法读取",
        )
    workbook = load_workbook(filename=path, read_only=True, data_only=True)
    sheet = workbook.active
    rows: list[list[str]] = []
    for raw in sheet.iter_rows(values_only=True):
        rows.append(["" if cell is None else str(cell).strip() for cell in raw])
    workbook.close()
    return rows


def _locate_header(rows: list[list[str]], source_name: str) -> tuple[int, dict[str, int]]:
    """定位表头行，返回 ``(表头行下标, 列名 → 列下标)``。

    表头 = 含有全部必需列名的那一行；前面几行是标题 / 汇总行，直接跳过。
    """
    best_index = -1
    best_hits: set[str] = set()
    for index, row in enumerate(rows[:50]):
        cells = {cell.strip() for cell in row}
        hits = cells & set(REQUIRED_COLUMNS)
        if len(hits) > len(best_hits):
            best_index, best_hits = index, hits
        if len(hits) == len(REQUIRED_COLUMNS):
            column_index = {cell.strip(): pos for pos, cell in enumerate(row) if cell.strip()}
            return index, column_index

    missing = tuple(col for col in REQUIRED_COLUMNS if col not in best_hits)
    raise ChargeAdapterError(
        code=ErrorCode.COLUMN_MISSING,
        source=source_name,
        missing_columns=missing,
        detail=f"前 50 行内未找到含全部必需列的表头行",
    )


def _row_to_values(
    row: list[str],
    column_index: dict[str, int],
    source_name: str,
    line_no: int,
) -> dict[str, str]:
    values: dict[str, str] = {}
    for column, position in column_index.items():
        cell = row[position] if position < len(row) else ""
        values[column] = cell.strip() if isinstance(cell, str) else str(cell).strip()
    return values


def _values_to_record(
    values: dict[str, str],
    source_name: str,
    line_no: int,
) -> NormalizedChargeRecord:
    # 必填列先查空：空值报「缺少必填值：列名」，而不是掉进解析器报「金额为空」
    for column in REQUIRED_COLUMNS:
        if not values.get(column):
            raise MissingRequiredField(COLUMN_FIELD_MAP[column], source_name)

    payload: dict[str, object] = {}
    for column, field_name in COLUMN_FIELD_MAP.items():
        raw = values.get(column, "")
        if field_name in ("order_no", "execution_no", "order_status"):
            payload[field_name] = raw or None
        elif field_name in ("order_start", "order_stop", "execution_time"):
            payload[field_name] = _parse_datetime(raw, column) if raw else None
        elif field_name == "amount":
            payload[field_name] = _parse_decimal(raw, column)
        elif field_name == "guide_price":
            payload[field_name] = _parse_decimal(raw, column) if raw else None
        elif field_name in ("daily_flag", "is_in_catalog"):
            payload[field_name] = _parse_bool(raw, column, source_name, line_no)
        elif field_name in ("charge_time", "admittime", "dischtime"):
            payload[field_name] = _parse_datetime(raw, column)
        else:
            payload[field_name] = raw
    return NormalizedChargeRecord.from_row(payload, source_name)


def load_drop_file(path: str | Path) -> tuple[list[NormalizedChargeRecord], list[SkippedRow], str]:
    """读一份投递文件，产出统一内部记录。

    Returns:
        ``(记录, 跳过的行, 编码名)``。
    """
    source = normalize_source(str(path))
    source_name = source.filename or str(path)
    if source_name.lower().endswith((".xlsx", ".xlsm")):
        rows = _read_excel_rows(source)
        encoding = "xlsx"
    else:
        rows, encoding = _read_csv_rows(source)

    if not rows:
        raise ChargeAdapterError(
            code=ErrorCode.EMPTY_BATCH,
            source=source_name,
            detail="文件为空",
        )

    header_index, column_index = _locate_header(rows, source_name)
    records: list[NormalizedChargeRecord] = []
    skipped: list[SkippedRow] = []
    fill_down: dict[str, str] = {}

    for offset, row in enumerate(rows[header_index + 1 :], start=1):
        line_no = header_index + 1 + offset
        if not any(cell.strip() for cell in row):
            skipped.append(SkippedRow(source_name, line_no, "空行"))
            continue
        if len(row) > len(column_index):
            skipped.append(
                SkippedRow(source_name, line_no, f"列数多于表头（{len(row)} > {len(column_index)}）")
            )
            continue

        values = _row_to_values(row, column_index, source_name, line_no)
        for column in FILL_DOWN_COLUMNS:
            if not values.get(column) and fill_down.get(column):
                values[column] = fill_down[column]

        try:
            record = _values_to_record(values, source_name, line_no)
        except MissingRequiredField as exc:
            column = FIELD_COLUMN_MAP.get(exc.field_name, exc.field_name)
            skipped.append(SkippedRow(source_name, line_no, f"缺少必填值：「{column}」"))
            continue
        except ValueError as exc:
            skipped.append(SkippedRow(source_name, line_no, str(exc)))
            continue

        for column in FILL_DOWN_COLUMNS:
            if values.get(column):
                fill_down[column] = values[column]
        records.append(record)

    return records, skipped, encoding


def load_charge_records(directory: str | Path) -> ChargeBatch:
    """扫描投递目录，取出全部费用明细。

    Args:
        directory: 投递目录（内含 csv / xlsx）。

    Returns:
        :class:`ChargeBatch`。

    Raises:
        ChargeAdapterError: 目录内一份可用文件都没有（``EMPTY_BATCH``）。
    """
    root = Path(directory)
    if not root.is_dir():
        raise ChargeAdapterError(
            code=ErrorCode.COLUMN_MISSING,
            source=str(root),
            detail="投递目录不存在",
        )

    files = sorted(
        p for p in root.iterdir() if p.is_file() and p.suffix.lower() in (".csv", ".xlsx", ".xlsm")
    )
    if not files:
        raise ChargeAdapterError(
            code=ErrorCode.EMPTY_BATCH,
            source=str(root),
            detail="投递目录内没有 csv / xlsx 文件",
        )

    batch = ChargeBatch()
    for path in files:
        records, skipped, encoding = load_drop_file(path)
        batch.records.extend(records)
        batch.skipped.extend(skipped)
        batch.sources.append(path.name)
        batch.encodings[path.name] = encoding

    if not batch.records:
        raise ChargeAdapterError(
            code=ErrorCode.EMPTY_BATCH,
            source=str(root),
            detail=f"读入 {len(batch.skipped)} 行全部为脏行，未取到任何费用明细",
        )
    return batch
