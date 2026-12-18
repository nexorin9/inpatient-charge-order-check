"""单一 ModelGateway（OpenAI-compatible）：complete_json(schema, messages) 唯一入口。

配置 MODEL_BASE_URL / MODEL_API_KEY / MODEL_NAME / MODEL_TIMEOUT（默认 30s）/
MODEL_MAX_RETRIES（默认 2）全部读环境变量，业务层不 import 任何厂商 SDK，只用 httpx。

协议：POST {base_url}/chat/completions，body 含 model / messages / response_format；
响应按 choices[0].message.content 的 JSON 解析；4xx 不重试（配置错），5xx 与超时
指数退避 ≤2 次后抛 ModelUnavailable；schema 校验失败重试 1 次。

可审计元数据（call_id / prompt_hash / latency / degraded）在 audit_meta 任务落地，
本模块通过 :class:`CallTrace` 暴露原始信息供其消费。
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Mapping

import httpx

from ..config import Config
from .errors import (
    CONNECT_TIMEOUT,
    MAX_RETRIES,
    ModelAuthError,
    ModelSchemaError,
    ModelUnavailable,
)
from .schema import ModelVerdict


@dataclass
class CallTrace:
    """一次调用的原始元数据（供 audit_meta 落盘）。"""

    call_id: str
    model: str
    prompt_hash: str
    latency_ms: int
    attempts: int
    degraded: bool = False
    verdict: str = ""


class ModelGateway:
    """OpenAI-compatible 单一网关。"""

    def __init__(
        self,
        config: Config | None = None,
        client: httpx.Client | None = None,
        schema_retries: int = 1,
    ) -> None:
        self.config = config or Config.from_env()
        self._client = client
        self.schema_retries = schema_retries
        self.last_trace: CallTrace | None = None

    def _url(self) -> str:
        return f"{self.config.model_base_url.rstrip('/')}/chat/completions"

    def complete_json(
        self,
        schema: Mapping[str, Any],
        messages: list[dict[str, str]],
    ) -> ModelVerdict:
        """唯一入口：结构化请求 → 校验后的 ModelVerdict。"""
        import hashlib
        prompt_hash = hashlib.sha256(
            json.dumps(messages, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        call_id = uuid.uuid4().hex
        started = time.monotonic()
        attempts = 0
        client = self._client or httpx.Client(
            timeout=httpx.Timeout(self.config.model_timeout, connect=CONNECT_TIMEOUT)
        )

        def _fail(degraded: bool, verdict: str = "") -> None:
            self.last_trace = CallTrace(
                call_id=call_id, model=self.config.model_name, prompt_hash=prompt_hash,
                latency_ms=int((time.monotonic() - started) * 1000), attempts=attempts,
                degraded=degraded, verdict=verdict,
            )

        try:
            for schema_attempt in range(self.schema_retries + 1):
                try:
                    resp = self._post(client, schema, messages)
                except ModelUnavailable:
                    _fail(degraded=True)
                    raise
                content = resp
                try:
                    payload = json.loads(content)
                    verdict = ModelVerdict(**payload)
                except Exception as exc:
                    if schema_attempt < self.schema_retries:
                        continue  # schema 校验失败重试 1 次
                    _fail(degraded=True)
                    raise ModelSchemaError(f"模型输出不符合 schema：{exc}") from exc
                _fail(degraded=False, verdict=verdict.verdict_label)
                return verdict
            _fail(degraded=True)
            raise ModelSchemaError("schema 校验重试后仍失败")
        finally:
            if self._client is None:
                client.close()

    def _post(
        self,
        client: httpx.Client,
        schema: Mapping[str, Any],
        messages: list[dict[str, str]],
    ) -> str:
        body = {
            "model": self.config.model_name,
            "messages": messages,
            "response_format": {"type": "json_schema", "json_schema": {"schema": dict(schema)}},
        }
        last_exc: Exception | None = None
        for attempt in range(self.config.model_max_retries + 1):
            try:
                resp = client.post(
                    self._url(),
                    json=body,
                    headers={"Authorization": f"Bearer {self.config.model_api_key}"},
                )
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_exc = exc
                if attempt < self.config.model_max_retries:
                    time.sleep(0.02 * (2**attempt))
                    continue
                raise ModelUnavailable(f"模型端点不可达：{exc}") from exc
            if 400 <= resp.status_code < 500:
                raise ModelAuthError(f"模型配置错误 HTTP {resp.status_code}（不重试）")
            if resp.status_code >= 500:
                last_exc = RuntimeError(f"HTTP {resp.status_code}")
                if attempt < self.config.model_max_retries:
                    time.sleep(0.02 * (2**attempt))
                    continue
                raise ModelUnavailable(f"模型服务错误：{last_exc}（退避 {self.config.model_max_retries} 次后失败）")
            data = resp.json()
            try:
                return data["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as exc:
                raise ModelSchemaError(f"响应结构不符合 OpenAI-compatible：{exc}") from exc
        raise ModelUnavailable(f"模型调用失败：{last_exc}")
