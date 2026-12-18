"""T6 规则表资产化验收：R1–R11 依据齐全、指向真实文件、待确认清单完整。"""

from __future__ import annotations

import pytest

from icc.rules.registry import (
    RULES,
    RULES_BY_ID,
    exempted_codes,
    list_by_severity,
    missing_basis_files,
)
from icc.rules.pending_inputs import PENDING_INPUTS, PENDING_KEYS


def test_all_eleven_rules_registered() -> None:
    assert len(RULES) == 11
    assert set(RULES_BY_ID) == {f"R{i}" for i in range(1, 12)}


def test_every_rule_has_nonempty_basis() -> None:
    for rule in RULES:
        basis = rule.basis
        for attr in ("source_file", "doc_no", "clause", "quote", "operator", "decidability"):
            value = getattr(basis, attr)
            assert value, f"{rule.id} 的 {attr} 为空"
        assert rule.operator, f"{rule.id} 无判定算子"
        assert rule.decidability in ("可判定", "需模型辅助", "不可判定")


def test_basis_points_to_existing_domain_files() -> None:
    """依据指向的 domain/ 文件必须真实存在（不凭印象写条款）。"""
    assert missing_basis_files() == (), missing_basis_files()


def test_four_pending_inputs_complete() -> None:
    assert len(PENDING_INPUTS) == 4
    assert PENDING_KEYS == {
        "hospital_refund_billing_rule",
        "price_item_connotation_dict",
        "catalog_version",
        "frequency_cap_dict",
    }
    assert all(item.is_empirical for item in PENDING_INPUTS)


def test_pending_inputs_unlock_the_right_rules() -> None:
    by_key = {item.key: item for item in PENDING_INPUTS}
    assert "R2" in by_key["price_item_connotation_dict"].unlocks_rules
    assert "R3" in by_key["price_item_connotation_dict"].unlocks_rules
    assert "R6" in by_key["catalog_version"].unlocks_rules
    assert "R7" in by_key["frequency_cap_dict"].unlocks_rules


def test_severity_grouping() -> None:
    errors = list_by_severity("error")
    warnings = list_by_severity("warning")
    assert len(errors) + len(warnings) == 11
    assert all(rule.severity == "error" for rule in errors)


def test_exempted_codes_enumerable() -> None:
    codes = exempted_codes()
    assert "E_DUPLICATE" in codes
    assert "E_INVALID_STATE" in codes
    assert "E_AMOUNT_MISMATCH" in codes


def test_decidability_flags() -> None:
    assert RULES_BY_ID["R5"].is_decidable
    assert RULES_BY_ID["R1"].is_decidable
