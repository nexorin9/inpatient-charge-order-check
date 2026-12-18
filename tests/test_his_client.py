"""T37 HIS 处置单回写客户端验收：请求头/体逐字段、凭据缺失、回执解析、无患者明细。"""

from __future__ import annotations

import httpx
import pytest

from icc.config import Config
from icc.models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from icc.models.finding import Finding
from icc.model.human_override import OverrideError
from icc.models.state_machine import confirm
from icc.writeback.his_client import (
    REQUIRED_BODY_FIELDS,
    HisWritebackClient,
    WritebackCredentialError,
    build_request_body,
)


def _confirmed():
    finding = Finding(
        charge_no="ZD1", encounter_no="IP1", basis_ref="R5@医保违规负面清单.md§4@L2",
        item_name="项目", amount="20.00", label="费用日期不在住院期间",
        severity=Severity.ERROR, suggested_action=SuggestedAction.EXPLAIN,
        responsible_role=ResponsibleRole.收费处经办,
    )
    ticket = confirm(finding, operator_code="op01")
    return ticket


def test_request_body_fields_exact() -> None:
    ticket = _confirmed()
    body = build_request_body(
        ticket.finding, operator_code=ticket.operator_code, confirmed_at=ticket.confirmed_at
    )
    assert tuple(k for k in REQUIRED_BODY_FIELDS if k in body) == REQUIRED_BODY_FIELDS
    assert body["encounter_no"] == "IP1" and body["charge_no"] == "ZD1"
    assert body["evidence_refs"] and body["operator"] == "op01"
    text = str(body)
    for leaked in ("姓名", "身份证", "patient_name"):
        assert leaked not in text


def test_unconfirmed_body_rejected() -> None:
    ticket = _confirmed()
    raw = ticket.finding.model_copy(deep=True)
    raw.state = ItemState.待核查
    with pytest.raises(OverrideError):
        build_request_body(raw, operator_code="op", confirmed_at="t")


def test_headers_and_receipt_parsing() -> None:
    captured = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["auth"] = req.headers.get("Authorization")
        captured["idem"] = req.headers.get("Idempotency-Key")
        captured["body"] = __import__("json").loads(req.content)
        return httpx.Response(
            200, json={"receipt_no": "RC-1", "accepted": True, "message": "ok"}
        )

    cfg = Config(his_base_url="http://his/v1", his_api_token="tok")
    client = HisWritebackClient(cfg, httpx.Client(transport=httpx.MockTransport(handler)))
    ticket = _confirmed()
    body = build_request_body(
        ticket.finding, operator_code="op", confirmed_at=ticket.confirmed_at
    )
    resp = client.submit(body, "KEY-1")
    assert resp.json()["receipt_no"] == "RC-1"
    assert captured["auth"] == "Bearer tok" and captured["idem"] == "KEY-1"
    assert captured["body"]["charge_no"] == "ZD1"


def test_missing_credentials_explicit() -> None:
    client = HisWritebackClient(Config(), httpx.Client())
    with pytest.raises(WritebackCredentialError) as exc:
        client.submit({k: "x" for k in REQUIRED_BODY_FIELDS}, "KEY")
    assert "HIS_BASE_URL" in str(exc.value) and "HIS_API_TOKEN" in str(exc.value)
