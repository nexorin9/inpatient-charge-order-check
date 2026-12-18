"""T4 金标准夹具验收：52 例、负样本 28 例、字段齐全、无患者可识别字段。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

GOLD_DIR = Path(__file__).resolve().parent / "gold"
STRESS_DIR = Path(__file__).resolve().parent / "stress"
CASES = json.loads((GOLD_DIR / "gold_cases.json").read_text(encoding="utf-8"))

REQUIRED_KEYS = {
    "case_id", "input", "expected_verdict", "expected_basis", "is_negative", "notes"
}
PATIENT_FIELDS = {"姓名", "身份证", "住院号", "patient_name", "id_card", "name"}


def test_case_count_and_negative_ratio() -> None:
    assert len(CASES) >= 50
    negatives = [c for c in CASES if c["is_negative"]]
    assert len(negatives) == 28
    assert len(negatives) / len(CASES) >= 0.50


def test_all_required_fields() -> None:
    for case in CASES:
        assert REQUIRED_KEYS <= set(case), case["case_id"]
        inp = case["input"]
        assert set(inp) >= {"fee_rows", "order_rows", "execution_rows", "encounter"}
        assert set(case["expected_verdict"]) >= {"label", "severity"}
        assert set(case["expected_basis"]) >= {"条款号", "出处"}


def test_verdict_self_consistent() -> None:
    for case in CASES:
        label = case["expected_verdict"]["label"]
        is_negative = case["is_negative"]
        if is_negative:
            assert label in ("unclassified", "no_action"), case["case_id"]
        else:
            assert label not in ("unclassified", "no_action"), case["case_id"]


def test_no_patient_identifiable_fields() -> None:
    text = (GOLD_DIR / "gold_cases.json").read_text(encoding="utf-8")
    for field in PATIENT_FIELDS:
        assert f'"{field}"' not in text


def test_stress_separated_from_gold() -> None:
    """压力集与金标准物理分开，且 stress 用例不在 gold 判定集内。"""
    gold_ids = {c["case_id"] for c in CASES}
    assert STRESS_DIR != GOLD_DIR
    if (STRESS_DIR / "manifest.json").exists():
        manifest = json.loads((STRESS_DIR / "manifest.json").read_text(encoding="utf-8"))
        assert manifest.get("used_for_pass_judgement") is False
    assert not any(cid.startswith("STRESS") for cid in gold_ids)


def test_basis_points_to_domain_file() -> None:
    round_root = GOLD_DIR.parents[2]
    for case in CASES:
        source = case["expected_basis"]["出处"]
        assert source.startswith("domain/"), case["case_id"]
        assert (round_root / source).exists(), f"{case['case_id']}: {source}"
