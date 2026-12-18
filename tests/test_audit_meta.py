"""T27 审计元数据验收：字段齐全、prompt_hash 可复现、无患者明细。"""

from __future__ import annotations

from icc.model.audit_meta import from_trace, prompt_hash_of, to_dict
from icc.model.gateway import CallTrace


def _trace():
    return CallTrace(call_id="c1", model="m", prompt_hash="h", latency_ms=12, attempts=1, degraded=False, verdict="no_action")


def test_all_fields_present() -> None:
    meta = from_trace(_trace(), encounter_no="IP1", charge_no="ZD1")
    data = to_dict(meta)
    for key in ("call_id", "model", "prompt_hash", "input_tokens", "output_tokens", "latency_ms", "verdict", "degraded", "timestamp"):
        assert key in data


def test_prompt_hash_reproducible() -> None:
    h1 = prompt_hash_of("模板", {"a": "1", "b": "2"})
    h2 = prompt_hash_of("模板", {"b": "2", "a": "1"})
    assert h1 == h2
    assert prompt_hash_of("模板", {"a": "3"}) != h1


def test_no_patient_detail() -> None:
    meta = from_trace(_trace(), encounter_no="IP1", charge_no="ZD1")
    assert "姓名" not in to_dict(meta)
    assert meta.encounter_no == "IP1" and meta.charge_no == "ZD1"


def test_degraded_flag_preserved() -> None:
    trace = _trace()
    trace.degraded = True
    assert from_trace(trace).degraded is True
