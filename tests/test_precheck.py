"""T25 分级预检器验收：ERROR 阻断 / WARNING 放行 / 归并 / 豁免须显式错误码。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest

from icc.models.charge import NormalizedChargeRecord as R
from icc.models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from icc.models.finding import Finding
from icc.rules.engine import merge_findings, run_engine
from icc.rules.merge import aggregate
from icc.rules.precheck import precheck


def _finding(charge_no, severity=Severity.ERROR, label="超指导价收费", state=ItemState.待核查):
    return Finding(
        charge_no=charge_no, encounter_no="IP1", basis_ref="负面清单.md§3.3",
        item_name="项目", amount="20.00", label=label, severity=severity,
        suggested_action=SuggestedAction.EXPLAIN,
        responsible_role=ResponsibleRole.收费处经办, state=state,
    )


def test_error_blocks_warning_passes() -> None:
    result = precheck([_finding("ZD1"), _finding("ZD2", Severity.WARNING)])
    assert len(result.blocked) == 1 and result.blocked[0].charge_no == "ZD1"
    assert any(f.charge_no == "ZD2" for f in result.submittable)
    assert "ZD1" in result.block_reasons


def test_submitted_error_not_blocked() -> None:
    result = precheck([_finding("ZD1", state=ItemState.已提交)])
    assert len(result.blocked) == 0


def test_exemption_requires_registered_code() -> None:
    with pytest.raises(ValueError):
        precheck([_finding("ZD1")], exemptions={"ZD1": "随便豁免"})
    result = precheck([_finding("ZD1")], exemptions={"ZD1": "E_DAILY_DAYS_LEGAL"})
    assert len(result.submittable) == 1 and "ZD1" in result.exempted


def test_merge_same_row_multiple_rules() -> None:
    a = _finding("ZD1", label="超指导价收费")
    b = _finding("ZD1", label="非目录收费")
    b.basis_ref = "负面清单.md§4-1"
    merged = merge_findings([a, b])
    assert len(merged) == 1
    assert "非目录收费" in merged[0].label
    assert "；" in merged[0].basis_ref
    assert "§4-1" in merged[0].basis_ref


def test_aggregate_cross_check() -> None:
    view = aggregate([_finding("ZD1"), _finding("ZD2"), _finding("ZD3", Severity.WARNING)])
    assert view.total == view.item_count == 3
    assert view.cross_check()
    assert all(g.count == len(g.findings) for g in view.groups)


def test_aggregate_empty_no_groups() -> None:
    assert aggregate([]).groups == []
