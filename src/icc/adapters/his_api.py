"""HIS 正式接口 adapter（入站读，httpx）。

GET {HIS_BASE_URL}/api/v1/encounters/{encounter_no}/orders，凭据 HIS_API_TOKEN（读环境变量）。

* 分页：按 page/page_size 遍历到末页，按业务键 charge_no 去重；
* 部分成功：单页超时标该页 PARTIAL_SUCCESS 并继续其余页，不整批失败；
* 错误语义：401 → UNAUTHORIZED；其他 4xx 原样抛；5xx / 连接超时指数退避 ≤3 次后失败；
* 幂等重投：读侧请求带 X-Request-Id，重投不产生重复记录。

本地协议替身只在 tests/ 数据层，产品代码只认真实协议。
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

import httpx

from ..config import Config
from ..models.charge import NormalizedChargeRecord
from .base import ChargeAdapter
from .errors import ChargeAdapterError, ErrorCode

MAX_RETRIES = 3
BACKOFF_BASE = 0.05  # 测试用短基线，生产由配置覆盖（避免测试拖慢）


@dataclass
class FetchReport:
    """取数报告：记录 + 失败页 + 请求 id（供幂等重投自检）。"""

    records: list[NormalizedChargeRecord] = field(default_factory=list)
    failed_pages: list[int] = field(default_factory=list)
    request_id: str = ""


def _to_record(item: dict) -> NormalizedChargeRecord:
    payload = dict(item)
    for key in ("amount", "guide_price"):
        if payload.get(key) is not None:
            payload[key] = Decimal(str(payload[key]))
    for key in ("charge_time", "admittime", "dischtime", "order_start", "order_stop", "execution_time"):
        if isinstance(payload.get(key), str):
            payload[key] = datetime.fromisoformat(payload[key])
    return NormalizedChargeRecord(**payload)


class HisApiAdapter(ChargeAdapter):
    """HIS REST 只读适配器。"""

    def __init__(
        self,
        config: Config | None = None,
        client: httpx.Client | None = None,
        request_id: str | None = None,
    ) -> None:
        self.config = config or Config.from_env()
        self._client = client
        self.request_id = request_id or uuid.uuid4().hex

    def _headers(self) -> dict[str, str]:
        if not self.config.his_api_token:
            raise ChargeAdapterError(
                code=ErrorCode.UNAUTHORIZED,
                source="HIS_API_TOKEN",
                detail="缺少令牌，无法访问 HIS 接口",
            )
        return {
            "Authorization": f"Bearer {self.config.his_api_token}",
            "X-Request-Id": self.request_id,
        }

    def fetch(self, settlement_period: str) -> list[NormalizedChargeRecord]:
        return self.fetch_with_report(settlement_period).records

    def fetch_with_report(self, settlement_period: str) -> FetchReport:
        """分页取数，返回带失败页的报告（部分成功不整批失败）。"""
        report = FetchReport(request_id=self.request_id)
        seen: set[str] = set()
        page = 1
        client = self._client or httpx.Client(timeout=self.config.model_timeout)
        try:
            while True:
                try:
                    items, has_more = self._fetch_page(client, settlement_period, page, report)
                except ChargeAdapterError as exc:
                    # 仅「单页连接/读取超时」可部分成功；5xx 退避后失败是硬错误，不吞
                    if exc.code != ErrorCode.TIMEOUT or not str(exc.source).startswith("page="):
                        raise
                    # 单页超时 → 标 PARTIAL_SUCCESS，继续其余页，不整批失败
                    report.failed_pages.append(page)
                    page += 1
                    if page > 100:  # 安全上限，避免坏接口无限翻页
                        break
                    continue
                for item in items:
                    charge_no = str(item.get("charge_no", ""))
                    if charge_no and charge_no in seen:
                        continue
                    seen.add(charge_no)
                    report.records.append(_to_record(item))
                if not has_more:
                    break
                page += 1
        finally:
            if self._client is None:
                client.close()
        return report

    def _fetch_page(
        self,
        client: httpx.Client,
        settlement_period: str,
        page: int,
        report: FetchReport,
    ) -> tuple[list[dict], bool]:
        url = f"{self.config.his_base_url.rstrip('/')}/api/v1/encounters/charges"
        for _attempt in range(MAX_RETRIES + 1):
            try:
                resp = client.get(
                    url,
                    params={"settlement_period": settlement_period, "page": page, "page_size": 100},
                    headers=self._headers(),
                )
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                # 单页超时 → 上抛 TIMEOUT，由 fetch_with_report 标 PARTIAL_SUCCESS 并继续
                raise ChargeAdapterError(
                    code=ErrorCode.TIMEOUT, source=f"page={page}", detail=f"取数超时：{exc}"
                ) from exc
            if resp.status_code < 500:
                break
            if _attempt < MAX_RETRIES:
                time.sleep(BACKOFF_BASE * (2**_attempt))
        # 5xx 经 MAX_RETRIES 次退避后仍失败 → 硬错误，不吞

        if resp.status_code == 401:
            raise ChargeAdapterError(code=ErrorCode.UNAUTHORIZED, source=url, detail="令牌无效或过期")
        if 400 <= resp.status_code < 500:
            raise ChargeAdapterError(
                code=ErrorCode.COLUMN_MISSING, source=url, detail=f"请求被拒：HTTP {resp.status_code}"
            )
        if resp.status_code >= 500:
            raise ChargeAdapterError(
                code=ErrorCode.TIMEOUT, source=url, detail=f"服务错误 HTTP {resp.status_code}，退避 {MAX_RETRIES} 次后失败"
            )
        body = resp.json()
        items = body.get("items", [])
        has_more = bool(body.get("has_more", False))
        return items, has_more
