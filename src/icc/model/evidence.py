"""依据对齐检索器：结论锚定依据条目 + 绑定证据行号。

依据库 = domain/rules + domain/dictionaries + 院内制度条目（本地文件，不引外部向量服务）。
按关键词 + 条号匹配，返回依据条目 id / 标题 / 出处（文件 + 文号 + 条款）。
每条结论必须带 ≥1 个 evidence_refs（依据条目 id + 源行号），绑定失败 → 不可提交。
检索结果不含患者明细。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..rules.registry import RULES, domain_path

ROUND_ROOT = domain_path("domain").parent


@dataclass(frozen=True)
class EvidenceEntry:
    """一条依据条目。"""

    entry_id: str
    title: str
    source_file: str
    doc_no: str
    clause: str
    keywords: tuple[str, ...]


def build_evidence_index() -> list[EvidenceEntry]:
    """从规则注册表构建依据库索引（不引向量服务）。"""
    entries: list[EvidenceEntry] = []
    for rule in RULES:
        basis = rule.basis
        keywords = tuple(
            kw for kw in (rule.name, basis.clause, basis.operator, basis.quote) if kw
        )
        entries.append(
            EvidenceEntry(
                entry_id=rule.id,
                title=rule.name,
                source_file=basis.source_file,
                doc_no=basis.doc_no,
                clause=basis.clause,
                keywords=keywords,
            )
        )
    return entries


def search(keyword: str, entries: list[EvidenceEntry] | None = None) -> list[EvidenceEntry]:
    """按关键词 + 条号本地匹配（大小写不敏感，命中任一关键词即返回）。"""
    entries = entries if entries is not None else build_evidence_index()
    needle = keyword.lower()
    return [
        e for e in entries
        if needle in e.entry_id.lower()
        or needle in e.title.lower()
        or needle in e.clause.lower()
        or any(needle in kw.lower() for kw in e.keywords)
    ]


def bind_ref(entry: EvidenceEntry, source_line: int) -> str:
    """依据条目 + 源行号 → evidence_ref 字符串。"""
    return f"{entry.entry_id}@{entry.source_file}#{entry.clause}@L{source_line}"


def resolve_ref(ref: str) -> EvidenceEntry | None:
    """把 evidence_ref 解析回依据条目（绑定失败返回 None → 不可提交）。"""
    parts = ref.split("@")
    if len(parts) < 2:
        return None
    entry_id = parts[0]
    return next((e for e in build_evidence_index() if e.entry_id == entry_id), None)


def assert_no_patient_detail(text: str) -> None:
    """检索结果不得含患者可识别字段。"""
    forbidden = ("姓名", "身份证", "住院号明文", "patient_name", "id_card")
    for field in forbidden:
        assert field not in text, f"检索结果含患者可识别字段：{field}"
