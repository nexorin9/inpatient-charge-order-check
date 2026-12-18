"""T36 命名锁验收：同批次并发第二把锁被拒（LOCK_CONFLICT）、异常路径后锁可回收。"""

from __future__ import annotations

import pytest

from icc.writeback.lock import LOCK_CONFLICT, LockConflict, NamedLock


def test_second_lock_rejected(tmp_path) -> None:
    with NamedLock("B1", lock_dir=tmp_path):
        with pytest.raises(LockConflict) as exc:
            NamedLock("B1", lock_dir=tmp_path).acquire()
        assert LOCK_CONFLICT in str(exc.value)


def test_different_batches_do_not_conflict(tmp_path) -> None:
    with NamedLock("B1", lock_dir=tmp_path):
        with NamedLock("B2", lock_dir=tmp_path):
            pass


def test_lock_released_after_exception(tmp_path) -> None:
    with pytest.raises(RuntimeError):
        with NamedLock("B3", lock_dir=tmp_path):
            raise RuntimeError("模拟写回异常")
    # 异常路径 finally 释放，第二次获取应成功
    with NamedLock("B3", lock_dir=tmp_path):
        pass


def test_released_lock_file_reclaimable(tmp_path) -> None:
    first = NamedLock("B4", lock_dir=tmp_path)
    first.acquire()
    assert first._path().exists()
    first.release()
    # 新实例（模拟另一进程）仍可获取：文件锁随 fd 关闭释放
    with NamedLock("B4", lock_dir=tmp_path):
        pass
