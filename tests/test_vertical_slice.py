"""端到端竖切：真实形态费用明细 → 第一条带依据的判定 → 落盘产物。

本文件是 Task 1 的验收证据：读一份**真实形态**的导出文件（GB18030 生僻字、多表头、
合并单元格、空行、脏行、缺列行、超长字段），跑出带依据锚点的差异判定并写出 CSV。
"""

from __future__ import annotations

import csv
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from icc.adapters.file_drop import load_charge_records
from icc.adapters.sources import (
    FileBytesSource,
    FilePathSource,
    detect_encoding,
    normalize_source,
)
from icc.export import FINDING_COLUMNS
from icc.models.charge import NormalizedChargeRecord

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = PROJECT_ROOT / "tests" / "samples"
SAMPLE_CSV = SAMPLES_DIR / "charge_detail_20261126.csv"

R5_BASIS_REF = "医保违规负面清单.md§4 智能审核规则第 6 条"


# ── 来源归一（主路径第一段）─────────────────────────────────────────────────


def test_normalize_source_coerces_every_input_shape() -> None:
    """str / Path / bytes 都要收敂成统一来源对象。"""
    assert isinstance(normalize_source(str(SAMPLE_CSV)), FilePathSource)
    assert isinstance(normalize_source(SAMPLE_CSV), FilePathSource)
    assert isinstance(normalize_source(b"\xef\xbb\xbfabc"), FileBytesSource)
    assert normalize_source(b"abc").read() == b"abc"


def test_detect_encoding_reports_gb18030_for_real_sample() -> None:
    """样例是 GB18030 编码——编码判定必须认出它。"""
    data = SAMPLE_CSV.read_bytes()
    assert detect_encoding(data) == "gb18030"
    assert b"\xef\xbb\xbf" not in data[:3]  # 不是 UTF-8 BOM


def test_detect_encoding_raises_when_undetectable() -> None:
    """编码判不出来必须显式报错，不静默替换字符。"""
    from icc.adapters.errors import ChargeAdapterError, ErrorCode

    with pytest.raises(ChargeAdapterError) as excinfo:
        detect_encoding(b"\x81\x20\xff\xfe\x81")
    assert excinfo.value.code == ErrorCode.ENCODING_UNDETECTED


# ── 文件投递 → 统一内部记录 ────────────────────────────────────────────────


def test_file_drop_reads_real_shaped_sample() -> None:
    """真实形态样例 → 统一内部记录；脏行跳过并计数，生僻字原样保留。"""
    batch = load_charge_records(SAMPLES_DIR)

    assert batch.sources == [SAMPLE_CSV.name]
    assert batch.encodings[SAMPLE_CSV.name] == "gb18030"
    # 9 行数据：5 行可用（其中 2 行合并单元格留空需向下填充），4 行跳过
    assert len(batch.records) == 5
    assert batch.skipped_count == 4

    reasons = "；".join(row.reason for row in batch.skipped)
    assert "金额无法解析" in reasons
    assert "缺少必填值" in reasons
    assert "列数多于表头" in reasons
    assert "空行" in reasons

    # 生僻字原样保留，且输出里没有替换字符
    names = [record.item_name for record in batch.records]
    assert "鿓苢（车前草）饮片" in names
    assert all("�" not in name for name in names)

    # 合并单元格向下填充：第 2、5 条继承了上一行的住院流水号与住院日期
    assert batch.records[1].encounter_no == "IP2026110001"
    assert batch.records[1].admittime == batch.records[0].admittime
    assert batch.records[4].encounter_no == "IP2026110002"

    # 超长字段不截断
    longest = max(names, key=len)
    assert len(longest) > 300

    # 金额是 Decimal，不是 float
    assert all(isinstance(record.amount, Decimal) for record in batch.records)
    assert batch.records[0].amount == Decimal("18.60")


def test_float_amount_is_rejected_at_construction() -> None:
    """float 金额在构造期即被拦下，不等到求和时才炸。"""
    with pytest.raises(Exception):
        NormalizedChargeRecord(
            encounter_no="IP1",
            charge_no="ZD1",
            item_code="0101",
            item_name="测试项目",
            class_code="甲",
            amount=0.1,  # type: ignore[arg-type]
            charge_time="2026-11-03 09:15:00",
            daily_flag=False,
            is_in_catalog=True,
            admittime="2026-11-02 10:00:00",
            dischtime="2026-11-20 11:00:00",
            settlement_period="2026-11",
        )


# ── 端到端：一条命令跑通并落盘 ────────────────────────────────────────────


def _run_cli(out_path: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(PROJECT_ROOT / "src")
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "icc.cli",
            "run-batch",
            "--source",
            "file",
            "--dir",
            str(SAMPLES_DIR),
            "--settlement-period",
            "2026-11",
            "--out",
            str(out_path),
        ],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )


def test_cli_end_to_end_produces_findings_csv_with_basis_anchor(tmp_path: Path) -> None:
    """一条命令可复现：产出至少 1 条带依据条款号与费用行号的判定。"""
    out_path = tmp_path / "findings.csv"
    result = _run_cli(out_path)

    assert result.returncode == 0, result.stderr
    assert out_path.exists(), "差异清单未落盘"

    with out_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == list(FINDING_COLUMNS)
        rows = list(reader)

    assert len(rows) >= 1
    for row in rows:
        assert row["费用行号"].strip(), "每行都必须带费用行号"
        assert row["依据条款号"].strip(), "每行都必须带依据条款号"
        assert row["住院流水号"].strip()

    # 依据条款号指向真实出处：负面清单 §4 智能审核规则第 6 条
    assert {row["依据条款号"] for row in rows} == {R5_BASIS_REF}
    # 两条越界：晚于出院宽限窗口（补传）与早于入院
    assert {row["费用行号"] for row in rows} == {"ZD2026110003", "ZD2026110004"}
    assert all(row["差异类别"] == "费用日期不在住院期间" for row in rows)
    assert all(row["严重度"] == "ERROR" for row in rows)

    # 导出不含患者可识别明细
    assert not {"姓名", "身份证", "住院号"} & set(FINDING_COLUMNS)

    # 终端输出报出批次摘要
    assert "已对齐" in result.stdout
    assert "依据" in result.stdout
