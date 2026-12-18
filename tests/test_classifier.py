"""T10 语义归类器验收：标签封闭、越界被拒、上下文无患者明细、缺证据落 pending_human。"""

from __future__ import annotations

import json

import httpx
import pytest

from icc.config import Config
from icc.model.classifier import assemble_context, classify
from icc.model.gateway import ModelGateway
from icc.models.enums import SEMANTIC_LABEL_VALUES, SemanticLabel
from icc.models.charge import NormalizedChargeRecord as R
from datetime import datetime
from decimal import Decimal


def _record():
    return R(
        encounter_no="IP1", charge_no="ZD1", order_no="O1", item_code="0101",
        item_name="术前禁食说明", class_code="甲", amount=Decimal("1.00"),
        charge_time=datetime(2026, 11, 10, 9), daily_flag=False, is_in_catalog=True,
        admittime=datetime(2026, 11, 2), dischtime=datetime(2026, 11, 20),
        settlement_period="2026-11",
    )


def _gw(payload: dict) -> ModelGateway:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}]})
    cfg = Config(model_base_url="http://x/v1", model_api_key="k", model_name="m")
    return ModelGateway(cfg, httpx.Client(transport=httpx.MockTransport(handler)))


def test_label_set_closed() -> None:
    assert len(SEMANTIC_LABEL_VALUES) == 7
    assert "unclassified" in SEMANTIC_LABEL_VALUES


def test_context_no_patient_detail() -> None:
    ctx = assemble_context(_record())
    for key in ("姓名", "身份证", "住院号", "patient_name"):
        assert key not in ctx
    assert ctx["encounter_no"] == "IP1" and ctx["charge_no"] == "ZD1"


def test_classify_happy_path() -> None:
    result = classify(
        _record(),
        _gw({"verdict_label": "执行与开立时间倒挂", "severity": "error", "evidence_refs": ["E1"]}),
        basis_ref="R5@L2",
    )
    # 模型吐中文展示名 → schema 归一化为封闭枚举值后再落结果
    assert result.label == SemanticLabel.执行与开立时间倒挂.value
    assert "E1" in result.evidence_refs and "R5@L2" in result.evidence_refs
    assert not result.pending_human


def test_missing_evidence_goes_pending_human() -> None:
    result = classify(
        _record(),
        _gw({"verdict_label": "no_action", "severity": "warning", "evidence_refs": []}),
    )
    # schema 层拒空 evidence_refs → 网关重试后抛 ModelSchemaError；
    # 归类器必须捕获并落 pending_human，不得让异常冒泡或自动放行
    assert result.pending_human
    assert result.label == SemanticLabel.unclassified.value
    assert result.model_error
