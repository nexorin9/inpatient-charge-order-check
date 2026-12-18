"""T9 ModelGateway 验收：结构化请求/响应、4xx 不重试、5xx 退避后抛错、schema 失败重试。"""

from __future__ import annotations

import json

import httpx
import pytest

from icc.config import Config
from icc.model.errors import ModelAuthError, ModelSchemaError, ModelUnavailable
from icc.model.gateway import ModelGateway
from icc.model.schema import verdict_schema

SCHEMA = verdict_schema()
MSG = [{"role": "user", "content": "测试"}]
VALID = {"verdict_label": "no_action", "severity": "warning", "evidence_refs": ["R5@L1"]}


def _cfg() -> Config:
    return Config(model_base_url="http://x/v1", model_api_key="k", model_name="m", model_timeout=1.0, model_max_retries=2)


def _content(payload: dict) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}]})


def test_structured_request_and_parse(monkeypatch) -> None:
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        seen.update(body)
        assert req.headers["Authorization"] == "Bearer k"
        return _content(VALID)

    gw = ModelGateway(_cfg(), httpx.Client(transport=httpx.MockTransport(handler)))
    verdict = gw.complete_json(SCHEMA, MSG)
    assert verdict.verdict_label == "no_action"
    assert seen["model"] == "m" and seen["messages"] == MSG
    assert "response_format" in seen


def test_4xx_not_retried() -> None:
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(401, json={"error": "bad"})

    gw = ModelGateway(_cfg(), httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(ModelAuthError):
        gw.complete_json(SCHEMA, MSG)
    assert calls["n"] == 1


def test_5xx_backoff_then_unavailable(monkeypatch) -> None:
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(500, json={"error": "down"})

    monkeypatch.setattr("icc.model.gateway.time.sleep", lambda _: None)
    gw = ModelGateway(_cfg(), httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(ModelUnavailable):
        gw.complete_json(SCHEMA, MSG)
    assert calls["n"] == 3  # 首次 + 2 次退避


def test_schema_failure_retried_once() -> None:
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return _content({"verdict_label": "越界标签", "severity": "error", "evidence_refs": ["X"]})
        return _content(VALID)

    gw = ModelGateway(_cfg(), httpx.Client(transport=httpx.MockTransport(handler)))
    verdict = gw.complete_json(SCHEMA, MSG)
    assert verdict.verdict_label == "no_action"
    assert calls["n"] == 2


def test_business_code_imports_no_vendor_sdk() -> None:
    from pathlib import Path
    src = Path(__file__).resolve().parent.parent / "src" / "icc"
    for file in src.rglob("*.py"):
        text = file.read_text(encoding="utf-8")
        assert "import openai" not in text
        assert "import anthropic" not in text
