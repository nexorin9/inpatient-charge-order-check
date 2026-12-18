"""T17 文件投递 adapter 验收：GB18030 生僻字 / 合并单元格 / 多表头 / 脏行 / 缺列 / 编码不可判。"""

from __future__ import annotations

import pytest

from icc.adapters.errors import ChargeAdapterError, ErrorCode
from icc.adapters.file_drop import load_charge_records, load_drop_file
from icc.adapters.sources import detect_encoding

SAMPLES = __import__("pathlib").Path(__file__).resolve().parent / "samples"


def test_gb18030_rare_char_preserved() -> None:
    records, skipped, encoding = load_drop_file(SAMPLES / "charge_detail_20261126.csv")
    assert encoding == "gb18030"
    assert any("鿓苢" in r.item_name for r in records)
    assert all("\ufffd" not in r.item_name for r in records)


def test_merged_cells_filled_down() -> None:
    records, _, _ = load_drop_file(SAMPLES / "charge_detail_20261126.csv")
    assert records[1].encounter_no == records[0].encounter_no
    assert records[1].admittime == records[0].admittime


def test_dirty_rows_skipped_and_counted() -> None:
    records, skipped, _ = load_drop_file(SAMPLES / "charge_detail_20261126.csv")
    reasons = "；".join(r.reason for r in skipped)
    assert "空行" in reasons
    assert "金额无法解析" in reasons
    assert "列数多于表头" in reasons
    assert len(records) >= 4


def test_overlong_field_not_truncated() -> None:
    records, _, _ = load_drop_file(SAMPLES / "charge_detail_20261126.csv")
    assert max(len(r.item_name) for r in records) > 300


def test_missing_column_reports_name(tmp_path) -> None:
    csv = tmp_path / "bad.csv"
    header = "住院流水号,费用行号,项目编码,项目名称,费用分类,金额,费用发生时间,是否按日计费,是否目录内,入院时间,出院时间"
    csv.write_text(header + "\nIP1,ZD1,0101,项目,甲,1.00,2026-11-03 09:00:00,否,是,2026-11-02 10:00:00,2026-11-20 11:00:00\n", encoding="utf-8")
    with pytest.raises(ChargeAdapterError) as excinfo:
        load_drop_file(csv)
    assert excinfo.value.code == ErrorCode.COLUMN_MISSING
    assert excinfo.value.missing_columns


def test_encoding_undetected_raises() -> None:
    with pytest.raises(ChargeAdapterError) as excinfo:
        detect_encoding(b"\x81\x20\xff\xfe\x81")
    assert excinfo.value.code == ErrorCode.ENCODING_UNDETECTED


def test_empty_batch_when_directory_has_no_csv(tmp_path) -> None:
    with pytest.raises(ChargeAdapterError) as excinfo:
        load_charge_records(tmp_path)
    assert excinfo.value.code == ErrorCode.EMPTY_BATCH
