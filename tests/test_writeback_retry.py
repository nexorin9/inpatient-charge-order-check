"""T39 退避重试验收：≤3 次、超次 pending_writeback、4xx 不退避、重投复用同键。"""

from __future__ import annotations

import httpx

from icc.writeback.idempotency import compute_idempotency_key
from icc.writeback.retry import (
    BASE_DELAY,
    MAX_ATTEMPTS,
    is_retriable,
    submit_with_retry,
)


def test_retriable_classification() -> None:
    assert is_retriable(httpx.ReadTimeout("t"))
    assert is_retriable(httpx.ConnectError("c"))

    def make_resp(status: int) -> httpx.Response:
        return httpx.Response(status, request=httpx.Request("POST", "http://x"))

    assert is_retriable(httpx.HTTPStatusError("5xx", request=make_resp(500), response=make_resp(500)))
    assert not is_retriable(httpx.HTTPStatusError("4xx", request=make_resp(400), response=make_resp(400)))


def test_success_first_attempt() -> None:
    calls = []
    outcome = submit_with_retry(lambda: calls.append(1) or "ok", sleeper=lambda _: None)
    assert outcome.response == "ok" and outcome.attempts == 1
    assert not outcome.pending_writeback


def test_timeout_exhausts_to_pending() -> None:
    sleeps = []

    def fail():
        raise httpx.ReadTimeout("timeout")

    outcome = submit_with_retry(
        fail, max_attempts=MAX_ATTEMPTS, base_delay=BASE_DELAY, sleeper=sleeps.append
    )
    assert outcome.attempts == 3 and outcome.pending_writeback
    assert sleeps == [0.5, 1.0]


def test_4xx_no_retry() -> None:
    calls = []

    def fail():
        calls.append(1)
        resp = httpx.Response(400, request=httpx.Request("POST", "http://x"))
        raise httpx.HTTPStatusError("bad", request=resp.request, response=resp)

    outcome = submit_with_retry(fail, sleeper=lambda _: None)
    assert len(calls) == 1 and not outcome.pending_writeback


def test_replay_reuses_same_key() -> None:
    kwargs = dict(
        encounter_no="IP1", charge_no="ZD1", action="stop",
        reason_code="虚构服务", evidence_refs=["R4@L1"],
    )
    key1 = compute_idempotency_key(**kwargs)
    key2 = compute_idempotency_key(**kwargs)
    assert key1 == key2  # 重投仍走同一幂等键，不产生第二张处置单
