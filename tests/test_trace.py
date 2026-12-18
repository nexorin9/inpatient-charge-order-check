"""T13 批次四段 trace 验收：四段顺序、失败批 failed、不可达不阻塞且有告警。"""

from __future__ import annotations

import httpx

from icc.batch.trace import (
    STAGE_EVENTS,
    STAGE_FAILED,
    STAGE_FINALIZE,
    STAGE_INIT,
    TraceClient,
    build_event,
)
from icc.config import Config


def test_event_payload_has_counts_only() -> None:
    event = build_event("B1", STAGE_INIT, {"差异": 3, "待人工": 1})
    assert event.batch_no == "B1" and event.counts == {"差异": 3, "待人工": 1}
    assert event.timestamp


def test_four_stages_in_order() -> None:
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        import json
        seen.append(json.loads(req.content)["stage"])
        return httpx.Response(200, json={"ok": True})

    cfg = Config(his_base_url="http://his", his_api_token="tok")
    client = TraceClient(cfg, httpx.Client(transport=httpx.MockTransport(handler)))
    client.init("B1")
    client.events("B1", {"差异": 1})
    client.finalize("B1", {"完成": 1})
    assert seen == [STAGE_INIT, STAGE_EVENTS, STAGE_FINALIZE]
    assert client.report.all_sent


def test_failed_batch_sends_failed() -> None:
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        import json
        seen.append(json.loads(req.content)["stage"])
        return httpx.Response(200, json={"ok": True})

    cfg = Config(his_base_url="http://his", his_api_token="tok")
    client = TraceClient(cfg, httpx.Client(transport=httpx.MockTransport(handler)))
    client.init("B2")
    client.failed("B2", {"失败": 1})
    assert STAGE_FAILED in seen and client.report.all_sent


def test_trace_unreachable_does_not_block() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    cfg = Config(his_base_url="http://his", his_api_token="tok")
    client = TraceClient(cfg, httpx.Client(transport=httpx.MockTransport(handler)))
    client.init("B3")  # 不抛异常
    client.events("B3", {"差异": 2})
    assert client.report.warnings and "不可达" in client.report.warnings[0]


def test_trace_missing_credentials_warns() -> None:
    client = TraceClient(Config(), httpx.Client())
    client.init("B4")
    assert any("凭据" in w for w in client.report.warnings)
