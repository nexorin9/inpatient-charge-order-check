"""T18 HIS 正式接口 adapter 验收：分页 / 部分成功 / 401 / 超时退避 / 幂等重投。

本地协议替身只在 tests/ 层（httpx.MockTransport），产品代码只认真实协议。
"""

from __future__ import annotations

import httpx
import pytest

from icc.adapters.errors import ChargeAdapterError, ErrorCode
from icc.adapters.his_api import HisApiAdapter
from icc.config import Config

SAMPLE = {
    "encounter_no": "IP-API-001", "charge_no": "ZD-API-001", "order_no": "O-API-001",
    "execution_no": "EX-API-001", "item_code": "0101010001", "item_name": "测试项目",
    "class_code": "甲", "amount": "18.60", "charge_time": "2026-11-10T09:00:00",
    "daily_flag": False, "is_in_catalog": True, "guide_price": "50.00", "order_status": "已通过",
    "order_start": "2026-11-10T08:00:00", "order_stop": None, "execution_time": "2026-11-10T08:30:00",
    "admittime": "2026-11-02T10:00:00", "dischtime": "2026-11-20T11:00:00",
    "settlement_period": "2026-11",
}


def _cfg() -> Config:
    return Config(his_base_url="https://his.intra.example", his_api_token="tok", model_timeout=1.0)


def _adapter(handler) -> HisApiAdapter:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return HisApiAdapter(config=_cfg(), client=client, request_id="req-fixed")


def test_pagination_traverses_all_pages() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        page = int(req.url.params.get("page", "1"))
        if page == 1:
            return httpx.Response(200, json={"items": [SAMPLE], "has_more": True})
        other = dict(SAMPLE, charge_no="ZD-API-002")
        return httpx.Response(200, json={"items": [other], "has_more": False})

    records = _adapter(handler).fetch("2026-11")
    assert len(records) == 2
    assert {r.charge_no for r in records} == {"ZD-API-001", "ZD-API-002"}


def test_idempotent_replay_no_duplicates() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers.get("X-Request-Id") == "req-fixed"
        assert req.headers.get("Authorization") == "Bearer tok"
        return httpx.Response(200, json={"items": [SAMPLE, SAMPLE], "has_more": False})

    records = _adapter(handler).fetch("2026-11")
    assert len(records) == 1  # 按 charge_no 去重


def test_401_raises_unauthorized() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "bad token"})

    with pytest.raises(ChargeAdapterError) as excinfo:
        _adapter(handler).fetch("2026-11")
    assert excinfo.value.code == ErrorCode.UNAUTHORIZED


def test_timeout_page_marked_partial_and_continues() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        page = int(req.url.params.get("page", "1"))
        if page == 1:
            raise httpx.TimeoutException("timeout")
        return httpx.Response(200, json={"items": [SAMPLE], "has_more": False})

    adapter = _adapter(handler)
    report = adapter.fetch_with_report("2026-11")
    assert 1 in report.failed_pages
    assert len(report.records) == 1  # 第 2 页照常产出


def test_5xx_retries_then_fails(monkeypatch) -> None:
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(500, json={"error": "down"})

    monkeypatch.setattr("icc.adapters.his_api.time.sleep", lambda _: None)
    with pytest.raises(ChargeAdapterError) as excinfo:
        _adapter(handler).fetch("2026-11")
    assert excinfo.value.code == ErrorCode.TIMEOUT
    assert calls["n"] == 4  # 首次 + 3 次退避重试（≤3 次退避）
