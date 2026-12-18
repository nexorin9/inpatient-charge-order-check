"""HIS 处置单回写客户端：POST {HIS_BASE_URL}/api/v1/charge/adjustments。

头：Authorization: Bearer {HIS_API_TOKEN} + Idempotency-Key + Content-Type: application/json。
请求体逐字段对齐 spec §2：encounter_no / charge_no / action / reason_code /
evidence_refs[](≥1) / operator / confirmed_at。
响应：{receipt_no, accepted, message}；以回执号为准，本地不自行宣布生效。
凭据缺失显式报错（CREDENTIAL_MISSING），不硬编码、不静默降级。
"""

from __future__ import annotations

import httpx

from ..config import Config
from ..models.finding import Finding
from ..model.human_override import OverrideError, build_writeback_body

CREDENTIAL_MISSING = "CREDENTIAL_MISSING"
WRITEBACK_PATH = "/api/v1/charge/adjustments"
REQUIRED_BODY_FIELDS = (
    "encounter_no",
    "charge_no",
    "action",
    "reason_code",
    "evidence_refs",
    "operator",
    "confirmed_at",
)


class WritebackCredentialError(RuntimeError):
    """回写凭据缺失。"""

    def __init__(self, missing: str) -> None:
        super().__init__(
            f"[{CREDENTIAL_MISSING}] 回写凭据缺失：{missing}；"
            "请信息科配置 HIS_BASE_URL / HIS_API_TOKEN 环境变量后重试"
        )


def build_request_body(
    finding: Finding, *, operator_code: str, confirmed_at: str
) -> dict:
    """从 confirm() 之后的 Finding 构造完整写回请求体。

    build_writeback_body 已保证未经确认的 Finding 被拒；这里补齐 operator / confirmed_at。
    """
    body = build_writeback_body(finding)
    body["operator"] = operator_code
    body["confirmed_at"] = confirmed_at
    for field in REQUIRED_BODY_FIELDS:
        if field not in body:
            raise OverrideError(f"写回请求体缺字段：{field}")
    if not body["evidence_refs"]:
        raise OverrideError("写回请求体 evidence_refs 至少 1 条")
    return body


class HisWritebackClient:
    """HIS 处置单回写（真实协议；替身只在 tests 层）。"""

    def __init__(
        self,
        config: Config | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.config = config or Config.from_env()
        self._client = client

    def submit(self, body: dict, idempotency_key: str) -> httpx.Response:
        """提交一张处置单；调用方负责幂等键与退避。"""
        missing = [
            name
            for name, value in (
                ("HIS_BASE_URL", self.config.his_base_url),
                ("HIS_API_TOKEN", self.config.his_api_token),
            )
            if not value
        ]
        if missing:
            raise WritebackCredentialError("、".join(missing))
        for field in REQUIRED_BODY_FIELDS:
            if field not in body:
                raise OverrideError(f"写回请求体缺字段：{field}")
        url = self.config.his_base_url.rstrip("/") + WRITEBACK_PATH
        headers = {
            "Authorization": f"Bearer {self.config.his_api_token}",
            "Idempotency-Key": idempotency_key,
            "Content-Type": "application/json",
        }
        client = self._client or httpx.Client(timeout=self.config.model_timeout)
        try:
            return client.post(url, json=body, headers=headers)
        finally:
            if self._client is None:
                client.close()
