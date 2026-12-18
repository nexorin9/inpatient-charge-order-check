"""可审计调用元数据：call_id / model / prompt_hash / input_tokens / output_tokens /
latency_ms / verdict / degraded / timestamp。

只记住院流水号与费用行号，不记姓名 / 身份证 / 住院号明文。
prompt_hash 取提示模板 + 输入摘要的 sha256，便于事后复现同一判定。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

from .gateway import CallTrace


@dataclass(frozen=True)
class AuditMeta:
    call_id: str
    model: str
    prompt_hash: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    verdict: str
    degraded: bool
    timestamp: str
    encounter_no: str = ""
    charge_no: str = ""


def from_trace(
    trace: CallTrace,
    *,
    encounter_no: str = "",
    charge_no: str = "",
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> AuditMeta:
    """从网关 CallTrace 落成审计元数据。"""
    return AuditMeta(
        call_id=trace.call_id,
        model=trace.model,
        prompt_hash=trace.prompt_hash,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        latency_ms=trace.latency_ms,
        verdict=trace.verdict,
        degraded=trace.degraded,
        timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        encounter_no=encounter_no,
        charge_no=charge_no,
    )


def prompt_hash_of(template: str, inputs: dict[str, str]) -> str:
    """提示模板 + 输入摘要的 sha256（同输入同值，可复现）。"""
    import hashlib

    payload = json.dumps({"template": template, "inputs": inputs}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def to_dict(meta: AuditMeta) -> dict:
    """落盘字典；不含患者可识别字段。"""
    data = asdict(meta)
    forbidden = {"姓名", "身份证", "住院号", "patient_name", "id_card"}
    assert not forbidden & set(data)
    return data
