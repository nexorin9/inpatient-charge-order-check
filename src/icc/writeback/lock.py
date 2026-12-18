"""命名锁（键 = 批次号）：进程内锁 + 文件锁两层。

锁冲突立即显式拒绝（LOCK_CONFLICT），不排队、不静默等待——
收费员看到「别人在跑」比干等强。锁释放在 finally 保证；进程异常退出后文件锁由 OS 回收。
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import tempfile
import threading
from pathlib import Path
from types import TracebackType

LOCK_CONFLICT = "LOCK_CONFLICT"

_registry: dict[str, threading.Lock] = {}
_registry_guard = threading.Lock()


class LockConflict(RuntimeError):
    """同批次已有写回执行器在跑。"""

    def __init__(self, batch_no: str) -> None:
        self.batch_no = batch_no
        super().__init__(
            f"[{LOCK_CONFLICT}] 批次 {batch_no} 已有写回执行器在跑，请稍后重试"
        )


class NamedLock:
    """批次级命名锁。with 语句保证异常路径也释放。"""

    def __init__(self, batch_no: str, *, lock_dir: str | Path | None = None) -> None:
        self.batch_no = batch_no
        root = Path(lock_dir) if lock_dir else Path(tempfile.gettempdir())
        self.lock_dir = root / "icc-writeback-locks"
        self._thread_lock: threading.Lock | None = None
        self._fd: int | None = None

    def _path(self) -> Path:
        digest = hashlib.sha256(self.batch_no.encode("utf-8")).hexdigest()[:24]
        return self.lock_dir / f"{digest}.lock"

    def acquire(self) -> "NamedLock":
        with _registry_guard:
            thread_lock = _registry.setdefault(self.batch_no, threading.Lock())
        if not thread_lock.acquire(blocking=False):
            raise LockConflict(self.batch_no)
        self._thread_lock = thread_lock
        try:
            self.lock_dir.mkdir(parents=True, exist_ok=True)
            fd = os.open(self._path(), os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                os.close(fd)
                raise LockConflict(self.batch_no) from exc
            self._fd = fd
        except Exception:
            self._release_thread_lock()
            raise
        return self

    def _release_thread_lock(self) -> None:
        if self._thread_lock is not None:
            self._thread_lock.release()
            self._thread_lock = None

    def release(self) -> None:
        if self._fd is not None:
            try:
                fcntl.flock(self._fd, fcntl.LOCK_UN)
            finally:
                os.close(self._fd)
                self._fd = None
        self._release_thread_lock()

    def __enter__(self) -> "NamedLock":
        return self.acquire()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.release()
