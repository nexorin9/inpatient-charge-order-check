"""幂等键计算：Idempotency-Key = sha256(encounter_no｜charge_no｜action｜reason_code｜evidence_hash)。

字段顺序固定、分隔符固定（全角竖线 ｜）。同输入同键；任一证据引用变化 → 键随之变化。
"""

from __future__ import annotations

import hashlib

SEPARATOR = "｜"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def evidence_hash(evidence_refs: list[str]) -> str:
    """证据引用集合的确定性哈希（排序后拼接，顺序无关、内容敏感）。"""
    return _sha256("|".join(sorted(evidence_refs)))


def compute_idempotency_key(
    *,
    encounter_no: str,
    charge_no: str,
    action: str,
    reason_code: str,
    evidence_refs: list[str],
) -> str:
    """固定字段序 + 固定分隔符的幂等键。"""
    payload = SEPARATOR.join(
        (
            encounter_no,
            charge_no,
            action,
            reason_code,
            evidence_hash(evidence_refs),
        )
    )
    return _sha256(payload)
