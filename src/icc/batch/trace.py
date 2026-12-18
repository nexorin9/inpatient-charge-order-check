"""批次四段 trace 客户端：init → events → finalize / failed。

POST {HIS_BASE_URL}/api/v1/batches/trace，凭据 HIS_API_TOKEN（环境变量）。
失败批次必须发 failed，不静默结束；trace 自身不可达时主判定不中断，
写结构化告警并计入批次摘要。事件载荷只含计数，不落明细行。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx

from ..config import Config

TRACE_PATH = "/api/v1/batches/trace"
STAGE_INIT = "init"
STAGE_EVENTS = "events"
STAGE_FINALIZE = "finalize"
STAGE_FAILED = "failed"


@dataclass(frozen=True)
class TraceEvent:
    batch_no: str
    stage: str
    counts: dict[str, int]
    timestamp: str


@dataclass
class TraceReport:
    stages: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def all_sent(self) -> bool:
        return STAGE_INIT in self.stages and (
            STAGE_FINALIZE in self.stages or STAGE_FAILED in self.stages
        )


def build_event(batch_no: str, stage: str, counts: dict[str, int]) -> TraceEvent:
    """构造事件载荷（只有计数，没有明细行）。"""
    return TraceEvent(
        batch_no=batch_no,
        stage=stage,
        counts=dict(counts),
        timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


class TraceClient:
    """四段 trace 上报。不可达不抛给主流程，收敛为告警。"""

    def __init__(
        self,
        config: Config | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.config = config or Config.from_env()
        self._client = client
        self.report = TraceReport()

    def _send(self, event: TraceEvent) -> bool:
        if not self.config.his_base_url or not self.config.his_api_token:
            self.report.warnings.append("trace 凭据未配置，跳过上报")
            return False
        url = self.config.his_base_url.rstrip("/") + TRACE_PATH
        payload = {
            "batch_no": event.batch_no,
            "stage": event.stage,
            "counts": event.counts,
            "timestamp": event.timestamp,
        }
        headers = {"Authorization": f"Bearer {self.config.his_api_token}"}
        client = self._client or httpx.Client(timeout=self.config.model_timeout)
        try:
            response = client.post(url, json=payload, headers=headers)
            if response.status_code >= 400:
                self.report.warnings.append(f"trace {event.stage} 上报 HTTP {response.status_code}")
                return False
            return True
        except (httpx.HTTPError, OSError) as exc:
            self.report.warnings.append(f"trace {event.stage} 不可达：{type(exc).__name__}")
            return False
        finally:
            if self._client is None:
                client.close()

    def _stage(self, batch_no: str, stage: str, counts: dict[str, int]) -> None:
        self.report.stages.append(stage)
        self._send(build_event(batch_no, stage, counts))

    def init(self, batch_no: str, counts: dict[str, int] | None = None) -> None:
        self._stage(batch_no, STAGE_INIT, counts or {})

    def events(self, batch_no: str, counts: dict[str, int]) -> None:
        self._stage(batch_no, STAGE_EVENTS, counts)

    def finalize(self, batch_no: str, counts: dict[str, int]) -> None:
        self._stage(batch_no, STAGE_FINALIZE, counts)

    def failed(self, batch_no: str, counts: dict[str, int]) -> None:
        """失败批次必须显式发 failed。"""
        self._stage(batch_no, STAGE_FAILED, counts)
