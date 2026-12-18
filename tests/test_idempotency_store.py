"""T35 幂等存储验收：同键同体复用回执、同键异体拒绝、并发同键只 1 条生效。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from icc.writeback.idempotency_store import (
    IDEMPOTENCY_KEY_REUSED,
    IdempotencyConflict,
    IdempotencyStore,
)


def test_same_key_same_body_reuses_receipt() -> None:
    store = IdempotencyStore()
    body = {"charge_no": "ZD1", "action": "stop"}
    store.put_if_absent("K1", body, "RC-FIRST")
    decision = store.check("K1", body)
    assert decision.accepted and decision.receipt_no == "RC-FIRST"
    assert "复用首次回执" in decision.message


def test_new_key_not_accepted() -> None:
    store = IdempotencyStore()
    assert not store.check("K-NEW", {"a": 1}).accepted


def test_same_key_different_body_rejected() -> None:
    store = IdempotencyStore()
    store.put_if_absent("K1", {"charge_no": "ZD1", "action": "stop"}, "RC1")
    with pytest.raises(IdempotencyConflict) as exc:
        store.put_if_absent("K1", {"charge_no": "ZD1", "action": "refund"}, "RC2")
    assert IDEMPOTENCY_KEY_REUSED in str(exc.value)
    assert store.size() == 1


def test_same_key_body_key_order_irrelevant() -> None:
    store = IdempotencyStore()
    store.put_if_absent("K1", {"b": 2, "a": 1}, "RC1")
    assert store.check("K1", {"a": 1, "b": 2}).accepted


def test_concurrent_same_key_only_one_record() -> None:
    store = IdempotencyStore()
    body = {"charge_no": "ZD9"}

    def submit(_):
        return store.put_if_absent("K-CONC", body, f"RC-{_}")

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(submit, range(8)))
    assert store.size() == 1
    assert len({r.receipt_no for r in results}) == 1
