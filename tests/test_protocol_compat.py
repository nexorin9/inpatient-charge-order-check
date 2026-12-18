"""T28 OpenAI-compatible 协议兼容性：真实 HTTP 协议替身（只在 tests/ 层）。"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stubs.openai_stub import StubServer  # noqa: E402

from icc.config import Config
from icc.model.errors import ModelAuthError, ModelSchemaError, ModelUnavailable
from icc.model.gateway import ModelGateway
from icc.model.schema import verdict_schema

MSG = [{"role": "user", "content": "测试协议"}]
SCHEMA = verdict_schema()


def _gw(server: StubServer, retries: int = 0) -> ModelGateway:
    cfg = Config(model_base_url=server.base_url, model_api_key="k", model_name="m", model_timeout=1.0, model_max_retries=retries)
    return ModelGateway(cfg)


def test_ok_response_parses() -> None:
    with StubServer("ok") as server:
        verdict = _gw(server).complete_json(SCHEMA, MSG)
        assert verdict.verdict_label == "no_action"
        assert verdict.evidence_refs


def test_bad_json_raises_schema_error() -> None:
    with StubServer("bad_json") as server:
        with pytest.raises(ModelSchemaError):
            _gw(server).complete_json(SCHEMA, MSG)


def test_schema_mismatch_raises() -> None:
    with StubServer("schema_mismatch") as server:
        with pytest.raises(ModelSchemaError):
            _gw(server).complete_json(SCHEMA, MSG)


def test_http_400_no_retry() -> None:
    with StubServer("http_400") as server:
        with pytest.raises(ModelAuthError):
            _gw(server).complete_json(SCHEMA, MSG)


def test_http_500_fails_after_retries() -> None:
    with StubServer("http_500") as server:
        with pytest.raises(ModelUnavailable):
            _gw(server, retries=2).complete_json(SCHEMA, MSG)


def test_stub_only_in_tests() -> None:
    src = Path(__file__).resolve().parent.parent / "src"
    for file in src.rglob("*.py"):
        assert "tests.stubs" not in file.read_text(encoding="utf-8")
        assert "openai_stub" not in file.read_text(encoding="utf-8")
