"""追加式审计链：审计行只增不改（不提供 update / delete 接口）。

字段：批次号、条目键、动作、操作者代号、时间、前后状态。
只落实体键与操作者代号，不落姓名 / 身份证 / 住院号明文。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from ..models.finding import Finding

FORBIDDEN_AUDIT_FIELDS = ("姓名", "身份证", "住院号", "patient_name", "id_card")
EXPORT_COLUMNS = (
    "batch_no", "item_key", "action", "operator_code",
    "timestamp", "before_state", "after_state", "detail",
)


@dataclass(frozen=True)
class AuditEntry:
    batch_no: str
    item_key: str
    action: str
    operator_code: str
    timestamp: str
    before_state: str
    after_state: str
    detail: str = ""

    def as_row(self) -> dict:
        return {column: getattr(self, column) for column in EXPORT_COLUMNS}


class AuditChain:
    """内存追加链；持久化由 BatchStore.append_audit 承担。

    故意不提供 update / delete / __setitem__ —— 审计行写入即不可变。
    """

    def __init__(self) -> None:
        self._entries: list[AuditEntry] = []

    def append(self, entry: AuditEntry) -> AuditEntry:
        text = " ".join(str(v) for v in entry.as_row().values())
        for field in FORBIDDEN_AUDIT_FIELDS:
            assert field not in text, f"审计行含患者可识别字段：{field}"
        self._entries.append(entry)
        return entry

    def record(
        self,
        *,
        batch_no: str,
        finding: Finding,
        action: str,
        operator_code: str,
        before_state: str,
        after_state: str,
        detail: str = "",
    ) -> AuditEntry:
        """以费用行号作为条目键落一条审计。"""
        return self.append(
            AuditEntry(
                batch_no=batch_no,
                item_key=finding.charge_no,
                action=action,
                operator_code=operator_code,
                timestamp="",  # 由调用方/持久化层填；内存链只保序
                before_state=before_state,
                after_state=after_state,
                detail=detail,
            )
        )

    def by_batch(self, batch_no: str) -> list[AuditEntry]:
        return [e for e in self._entries if e.batch_no == batch_no]

    def export(self, batch_no: str | None = None) -> list[dict]:
        """列序固定，供内审与飞检取用。"""
        entries: Iterable[AuditEntry] = (
            self._entries if batch_no is None else self.by_batch(batch_no)
        )
        return [e.as_row() for e in entries]

    def __len__(self) -> int:
        return len(self._entries)
