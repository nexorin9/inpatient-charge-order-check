"""T33 证据链完整性校验验收：锚点缺失即不可提交，不补不猜。"""

from __future__ import annotations

from icc.models.enums import ResponsibleRole, Severity, SuggestedAction
from icc.models.evidence_chain import validate_anchor, validate_chain
from icc.models.finding import Finding


def _finding(**kw):
    base = dict(
        charge_no="ZD1", encounter_no="IP1", order_no="O1", execution_no="EX1",
        basis_ref="医保违规负面清单.md§4", item_name="项目", amount="20.00",
        label="费用日期不在住院期间", severity=Severity.ERROR,
        suggested_action=SuggestedAction.EXPLAIN,
        responsible_role=ResponsibleRole.收费处经办,
    )
    base.update(kw)
    return Finding(**base)


def test_complete_anchors_submittable() -> None:
    check = validate_anchor(_finding())
    assert check.submittable and not check.missing


def test_missing_charge_no_blocks() -> None:
    check = validate_anchor(_finding(charge_no=""))
    assert not check.submittable
    assert any("charge_no" in m for m in check.missing)


def test_missing_basis_ref_blocks() -> None:
    check = validate_anchor(_finding(basis_ref=""))
    assert not check.submittable
    assert any("basis_ref" in m for m in check.missing)


def test_optional_anchors_none_marked_explicitly() -> None:
    check = validate_anchor(_finding(order_no=None, execution_no=None))
    assert check.submittable  # 可空但不阻断
    assert "医嘱号缺失" in check.reason and "执行记录号缺失" in check.reason


def test_invalid_basis_ref_blocks() -> None:
    check = validate_anchor(_finding(basis_ref="随便写"))
    assert not check.submittable
    assert any("无法解析" in m for m in check.missing)


def test_batch_validation_counts() -> None:
    result = validate_chain([_finding(), _finding(charge_no="ZD2", basis_ref=""), _finding(charge_no="ZD3")])
    assert result.submittable_count == 2
    assert result.blocked_count == 1
