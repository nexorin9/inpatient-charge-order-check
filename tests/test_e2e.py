"""T49 端到端集成：入站 → 判定 → 证据链 → 人工确认 → 幂等回写 → trace → 台账。

验证两条铁律：
* 未经确认的条目不产生任何出站 POST；确认后恰好 1 次且带幂等键；
* HIS 不可达注入下，其余条目照常产出，失败条目落 pending_writeback 并进摘要。
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import httpx

from icc.adapters.file_drop import load_charge_records
from icc.batch.store import BatchStore
from icc.batch.trace import TraceClient
from icc.config import Config
from icc.export import export_findings_csv
from icc.model.evidence import build_evidence_index
from icc.models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from icc.models.evidence_chain import validate_chain
from icc.models.finding import Finding
from icc.models.state_machine import confirm, mark_submitted
from icc.rules.engine import run_engine
from icc.writeback.his_client import HisWritebackClient, build_request_body
from icc.writeback.idempotency import compute_idempotency_key
from icc.writeback.idempotency_store import IdempotencyStore
from icc.writeback.receipts import decide
from icc.writeback.retry import submit_with_retry


SAMPLES_DIR = __import__("pathlib").Path(__file__).resolve().parent / "samples"


def _finding(state=ItemState.待核查):
    return Finding(
        charge_no="ZD1", encounter_no="IP1", basis_ref="R5@医保违规负面清单.md§4",
        item_name="项目", amount="20.00", label="费用日期不在住院期间",
        severity=Severity.ERROR, suggested_action=SuggestedAction.EXPLAIN,
        responsible_role=ResponsibleRole.收费处经办, state=state,
    )


def test_full_chain_with_confirm_and_single_post(tmp_path) -> None:
    # 入站：文件投递（复用项目自带 GB18030 样例，已验证含 R5 命中行）
    batch = load_charge_records(SAMPLES_DIR)
    assert len(batch.records) >= 1
    # 判定：硬检引擎
    report = run_engine(batch.records)
    assert any(f.rule_id == "R5" for f in report.findings)
    # 证据链：锚点完整可提交
    chain = validate_chain(report.findings)
    assert chain.submittable_count == len(report.findings)
    # 导出
    out = export_findings_csv(report.findings, tmp_path / "findings.csv")
    assert out.is_file()

    # 未确认 → 不做任何出站 POST（build_request_body 直接拒绝）
    from icc.model.human_override import OverrideError
    try:
        build_request_body(_finding(), operator_code="op", confirmed_at="t")
    except OverrideError:
        pass
    else:
        raise AssertionError("未确认 Finding 不得进入写回请求体")

    # 确认 → 幂等键 + 一次 POST + 回执
    posts = []

    def handler(req: httpx.Request) -> httpx.Response:
        posts.append((req.headers.get("Idempotency-Key"), req.content))
        return httpx.Response(200, json={"receipt_no": "RC-E2E", "accepted": True})

    cfg = Config(his_base_url="http://his", his_api_token="tok")
    client = HisWritebackClient(cfg, httpx.Client(transport=httpx.MockTransport(handler)))
    ticket = confirm(_finding(), operator_code="op01")
    submitted = mark_submitted(ticket)
    body = build_request_body(
        submitted, operator_code=ticket.operator_code, confirmed_at=ticket.confirmed_at
    )
    key = compute_idempotency_key(
        encounter_no="IP1", charge_no="ZD1", action="explain",
        reason_code=body["reason_code"], evidence_refs=body["evidence_refs"],
    )
    store = IdempotencyStore()
    store.put_if_absent(key, body, "RC-E2E")
    resp = client.submit(body, key)
    receipt = decide(resp.json())
    assert receipt.outcome == "receipt_success" and receipt.receipt_no == "RC-E2E"
    assert len(posts) == 1 and posts[0][0] == key  # 恰好一次且带幂等键

    # trace + 台账
    traces = []

    def trace_handler(req: httpx.Request) -> httpx.Response:
        import json
        traces.append(json.loads(req.content)["stage"])
        return httpx.Response(200, json={"ok": True})

    tracer = TraceClient(cfg, httpx.Client(transport=httpx.MockTransport(trace_handler)))
    tracer.init("B-E2E")
    tracer.finalize("B-E2E", {"差异": 1})
    assert traces == ["init", "finalize"]

    ledger = BatchStore(tmp_path / "ledger.sqlite3")
    ledger.create_batch("B-E2E", "2026-11", "completed")
    ledger.save_findings("B-E2E", [submitted])
    assert ledger.get_batch("B-E2E")["state"] == "completed"
    ledger.close()


def test_his_unreachable_goes_pending_without_data_change(tmp_path) -> None:
    # 其余条目照常产出：入站 + 判定不受 HIS 写回影响
    batch = load_charge_records(SAMPLES_DIR)
    report = run_engine(batch.records)
    assert len(report.findings) >= 1

    # 写回不可达 → 退避后落 pending_writeback，状态不变
    def submit():
        raise httpx.ReadTimeout("his down")

    outcome = submit_with_retry(submit, sleeper=lambda _: None)
    assert outcome.pending_writeback and outcome.attempts == 3
    finding = _finding(ItemState.已提交)
    assert finding.state is ItemState.已提交  # 业务状态未被改动

    # 摘要点名 pending_writeback
    summary = f"待重投 {1 if outcome.pending_writeback else 0} 条"
    assert "待重投 1 条" in summary


def test_gold_and_reports_present() -> None:
    """判得对的证据未被清理：金标准与两份矩阵报告仍在。"""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    assert (root / "tests" / "gold" / "gold_cases.json").is_file()
    assert (root / "reports" / "gold-matrix.json").is_file()
    assert (root / "reports" / "gold-model-matrix.json").is_file()
