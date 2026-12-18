"""写回退避重试：指数退避基线 0.5s，×2，上限 3 次。

仅对可重试错误（5xx / 超时）退避；4xx 不退避。超次 → pending_writeback，
不改业务状态、不丢弃；pending 条目可单独重投且复用同一幂等键。
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

BASE_DELAY = 0.5
MAX_ATTEMPTS = 3

#: 不可重试的 HTTP 状态区间（4xx 配置/业务错，重试只会重复犯错）。
NON_RETRYABLE_4XX = range(400, 500)


@dataclass(frozen=True)
class RetryOutcome:
    response: httpx.Response | None
    attempts: int
    pending_writeback: bool
    reason: str = ""


def is_retriable(exc: BaseException) -> bool:
    """5xx / 超时可重试；4xx 不退避。"""
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code >= 500
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status >= 500
    return False


def submit_with_retry(
    submit,
    *,
    max_attempts: int = MAX_ATTEMPTS,
    base_delay: float = BASE_DELAY,
    sleeper=time.sleep,
) -> RetryOutcome:
    """执行提交函数，可重试错误退避到上限；超次落 pending_writeback。"""
    last_exc: BaseException | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return RetryOutcome(response=submit(), attempts=attempt, pending_writeback=False)
        except Exception as exc:  # noqa: BLE001 - 逐类判定可重试性
            last_exc = exc
            if not is_retriable(exc) or attempt >= max_attempts:
                return RetryOutcome(
                    response=None,
                    attempts=attempt,
                    pending_writeback=is_retriable(exc),
                    reason=f"{type(exc).__name__}: {exc}",
                )
            sleeper(base_delay * (2 ** (attempt - 1)))
    return RetryOutcome(
        response=None,
        attempts=max_attempts,
        pending_writeback=True,
        reason=f"{type(last_exc).__name__}: {last_exc}" if last_exc else "重试耗尽",
    )
