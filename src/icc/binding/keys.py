"""三级实体键：encounter_no > charge_no > order_no（execution_no 辅助）。

键规范化：去空白、统一大小写（仅 ASCII 字母）、全角半角归一（全角数字/字母转半角）。
费用行是否直带 order_no 属院方实现差异 → 支持「直带」与「时间窗匹配」两种适配。
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass


def normalize_key(value: str) -> str:
    """全角转半角 + 去首尾空白 + ASCII 大写归一。"""
    if value is None:
        return ""
    normalized = unicodedata.normalize("NFKC", value).strip()
    return "".join(ch.upper() if "a" <= ch <= "z" else ch for ch in normalized)


@dataclass(frozen=True)
class EntityKeys:
    """一条费用行的三级键。"""

    encounter_no: str
    charge_no: str
    order_no: str | None = None
    execution_no: str | None = None

    @classmethod
    def from_record(cls, record) -> "EntityKeys":
        return cls(
            encounter_no=normalize_key(record.encounter_no),
            charge_no=normalize_key(record.charge_no),
            order_no=normalize_key(record.order_no) if record.order_no else None,
            execution_no=normalize_key(record.execution_no) if record.execution_no else None,
        )

    def primary(self) -> tuple[str, str]:
        return (self.encounter_no, self.charge_no)
