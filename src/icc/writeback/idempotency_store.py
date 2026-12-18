"""幂等存储：幂等键 → 回执号 + 请求体 sha256 的持久化映射。

同键同体重投 → 复用首次回执号（accepted=true）；同键异体 → IDEMPOTENCY_KEY_REUSED 显式拒绝。
进程内并发同键只允许一条生效，其余走复用路径。存储实现可换成 SQLite（台账任务）。
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from datetime import datetime, timezone

IDEMPOTENCY_KEY_REUSED = "IDEMPOTENCY_KEY_REUSED"


class IdempotencyConflict(ValueError):
    """同键异体（复用同一幂等键提交不同请求体）。"""

    def __init__(self, key: str) -> None:
        self.key = key
        super().__init__(
            f"[{IDEMPOTENCY_KEY_REUSED}] 幂等键 {key[:16]}… 已用于不同请求体，拒绝提交"
        )


def body_sha256(body: dict) -> str:
    """请求体确定性哈希（键排序、中文不转义）。"""
    raw = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class IdempotencyRecord:
    key: str
    receipt_no: str
    body_hash: str
    created_at: str


@dataclass(frozen=True)
class ReuseDecision:
    accepted: bool
    receipt_no: str
    message: str


class IdempotencyStore:
    """线程安全的幂等映射（进程内；持久化接口见 batch/store.py）。"""

    def __init__(self) -> None:
        self._records: dict[str, IdempotencyRecord] = {}
        self._lock = threading.Lock()

    def check(self, key: str, body: dict) -> ReuseDecision:
        """同键重投判定：同体复用回执；异体拒绝。"""
        digest = body_sha256(body)
        with self._lock:
            record = self._records.get(key)
        if record is None:
            return ReuseDecision(accepted=False, receipt_no="", message="新请求，可提交")
        if record.body_hash != digest:
            raise IdempotencyConflict(key)
        return ReuseDecision(
            accepted=True,
            receipt_no=record.receipt_no,
            message="重复提交，已复用首次回执",
        )

    def put_if_absent(self, key: str, body: dict, receipt_no: str) -> IdempotencyRecord:
        """首次提交落映射；同键同体返回原记录，同键异体拒绝。"""
        digest = body_sha256(body)
        with self._lock:
            existing = self._records.get(key)
            if existing is not None:
                if existing.body_hash != digest:
                    raise IdempotencyConflict(key)
                return existing
            record = IdempotencyRecord(
                key=key,
                receipt_no=receipt_no,
                body_hash=digest,
                created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            )
            self._records[key] = record
            return record

    def get(self, key: str) -> IdempotencyRecord | None:
        with self._lock:
            return self._records.get(key)

    def size(self) -> int:
        with self._lock:
            return len(self._records)
