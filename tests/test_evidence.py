"""T29 依据对齐检索器验收：条目可解析回源文件条款、绑定失败不可提交、无患者明细。"""

from __future__ import annotations

from icc.model.evidence import (
    bind_ref,
    build_evidence_index,
    resolve_ref,
    search,
    assert_no_patient_detail,
)


def test_index_has_all_rules() -> None:
    index = build_evidence_index()
    assert {e.entry_id for e in index} == {f"R{i}" for i in range(1, 12)}


def test_search_finds_by_keyword() -> None:
    found = search("费用日期")
    assert any(e.entry_id == "R5" for e in found)


def test_entry_resolves_to_source_file() -> None:
    entry = next(e for e in build_evidence_index() if e.entry_id == "R5")
    assert entry.source_file.startswith("domain/")
    assert entry.clause
    assert_no_patient_detail(entry.title)


def test_bind_ref_includes_line() -> None:
    entry = next(e for e in build_evidence_index() if e.entry_id == "R5")
    ref = bind_ref(entry, 42)
    assert "R5" in ref and "L42" in ref
    assert resolve_ref(ref).entry_id == "R5"


def test_unbindable_ref_returns_none() -> None:
    assert resolve_ref("任意乱写") is None
