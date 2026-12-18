"""T41 追加式审计链验收：只增不改、列序固定、导出无患者可识别字段。"""

from __future__ import annotations

import pytest

from icc.batch.audit import EXPORT_COLUMNS, AuditChain, AuditEntry
from icc.models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from icc.models.finding import Finding


def _finding():
    return Finding(
        charge_no="ZD1", encounter_no="IP1", basis_ref="R5@L1", item_name="项目",
        amount="20.00", label="费用日期不在住院期间", severity=Severity.ERROR,
        suggested_action=SuggestedAction.EXPLAIN, responsible_role=ResponsibleRole.收费处经办,
    )


def test_append_only_and_fixed_columns() -> None:
    chain = AuditChain()
    entry = AuditEntry(
        batch_no="B1", item_key="ZD1", action="confirm", operator_code="op01",
        timestamp="2026-11-22T09:00:00+00:00", before_state="pending_review",
        after_state="pending_confirm",
    )
    chain.append(entry)
    assert len(chain) == 1
    assert tuple(chain.export("B1")[0].keys()) == EXPORT_COLUMNS
    assert not hasattr(chain, "update") and not hasattr(chain, "delete")


def test_record_uses_charge_no_as_item_key() -> None:
    chain = AuditChain()
    chain.record(
        batch_no="B1", finding=_finding(), action="confirm", operator_code="op01",
        before_state="pending_review", after_state="pending_confirm",
    )
    assert chain.by_batch("B1")[0].item_key == "ZD1"


def test_export_has_no_patient_detail() -> None:
    chain = AuditChain()
    chain.append(
        AuditEntry("B1", "ZD1", "confirm", "op01", "t", "pending_review", "pending_confirm", "无异常")
    )
    text = str(chain.export("B1"))
    for leaked in ("姓名", "身份证", "住院号", "patient_name"):
        assert leaked not in text
