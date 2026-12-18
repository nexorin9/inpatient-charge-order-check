"""CLI 运维通道：run-batch / export / replay / doctor。

CLI 只作运维排障通道（跑批 / 导出 / 重放 / doctor），**不是现场主路径**——现场主入口
是桌面窗口（PySide6 主窗口 + 系统托盘常驻）。

退出码：0 成功；1 业务失败（取数 / 判定 / 导出出错）；2 参数错误。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .adapters.errors import ChargeAdapterError
from .adapters.file_drop import load_charge_records
from .batch.replay import STEP_ORDER, replay, steps_from
from .config import Config, missing_credentials
from .export import export_findings_csv, export_findings_xlsx
from .models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from .models.finding import Finding
from .rules.numeric_checks import check_r5_date_window


def _finding_from_row(row: dict) -> Finding:
    """从 findings.json 的一行还原 Finding。"""
    return Finding(
        charge_no=row["charge_no"],
        encounter_no=row["encounter_no"],
        order_no=row.get("order_no"),
        execution_no=row.get("execution_no"),
        basis_ref=row["basis_ref"],
        item_name=row.get("item_name", "—"),
        amount=str(row.get("amount", "0.00")),
        label=row.get("label", "—"),
        severity=Severity(row.get("severity", "error")),
        suggested_action=SuggestedAction(row.get("suggested_action", "explain")),
        responsible_role=ResponsibleRole(row.get("responsible_role", "billing_clerk")),
        state=ItemState(row.get("state", "pending_review")),
        reason=row.get("reason", ""),
        rule_id=row.get("rule_id"),
    )


def _filter_by_period(records, settlement_period: str | None):
    """按结算期间过滤；结算期间为空时按费用发生时间所在月份推导。"""
    if not settlement_period:
        return records
    kept = []
    for record in records:
        period = record.settlement_period or record.charge_time.strftime("%Y-%m")
        if period == settlement_period:
            kept.append(record)
    return kept


def cmd_run_batch(args: argparse.Namespace) -> int:
    """跑一次批处理：取数 → 判定 → 导出差异清单。"""
    try:
        batch = load_charge_records(args.dir)
    except ChargeAdapterError as exc:
        print(f"取数失败：{exc}", file=sys.stderr)
        return 1

    records = _filter_by_period(batch.records, args.settlement_period)
    if not records:
        print(
            f"结算期间 {args.settlement_period} 未取到费用明细——本批次不产出「无差异」结论。",
            file=sys.stderr,
        )
        return 1

    findings = []
    for record in records:
        finding = check_r5_date_window(record)
        if finding is not None:
            findings.append(finding)

    out_path = Path(args.out)
    if out_path.suffix.lower() in (".xlsx", ".xlsm"):
        written = export_findings_xlsx(findings, out_path)
    else:
        written = export_findings_csv(findings, out_path)

    print(f"来源文件：{'、'.join(batch.sources)}")
    print(
        f"已对齐 {len(records)} 条费用行 · 发现 {len(findings)} 条差异 · "
        f"硬检命中 {len(findings)} 条 · 跳过 {batch.skipped_count} 行（脏行）"
    )
    for finding in findings:
        print(
            f"  [{finding.severity.name}] {finding.charge_no} {finding.item_name} "
            f"{finding.amount} · {finding.label} · 依据 {finding.basis_ref}"
        )
    print(f"差异清单已写出：{written}")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    """导出：把 findings.json（列表）转成 CSV / XLSX。"""
    import json

    source = Path(args.input)
    if not source.is_file():
        print(f"输入文件不存在：{source}", file=sys.stderr)
        return 1
    try:
        rows = json.loads(source.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        print(f"读取 findings 失败：{exc}", file=sys.stderr)
        return 1
    if not isinstance(rows, list):
        print("findings 文件应为 JSON 数组", file=sys.stderr)
        return 1
    findings = [_finding_from_row(row) for row in rows]
    out = Path(args.out)
    written = (
        export_findings_xlsx(findings, out)
        if out.suffix.lower() in (".xlsx", ".xlsm")
        else export_findings_csv(findings, out)
    )
    print(f"已导出 {len(findings)} 条差异：{written}")
    return 0


def cmd_replay(args: argparse.Namespace) -> int:
    """重放：从指定步骤重跑批次，产出对照计数（不重复写回）。"""
    import json

    source = Path(args.batch)
    if not source.is_file():
        print(f"批次快照不存在：{source}", file=sys.stderr)
        return 1
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        print(f"读取批次快照失败：{exc}", file=sys.stderr)
        return 1
    before = [_finding_from_row(r) for r in payload.get("before", [])]
    after = [_finding_from_row(r) for r in payload.get("after", before)]
    report = replay(
        payload.get("batch_no", "—"),
        args.step,
        before=before,
        after=after,
        submit_fn=None,  # CLI 排障通道绝不触发真实出站写回
    )
    print(
        f"重放 {report.batch_no}（自 {report.from_step}）："
        f"改判 {report.diff.changed} / 新增 {report.diff.added} / 消失 {report.diff.removed}；"
        f"写回调用 {report.writeback_calls} 次"
    )
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    """doctor：缺凭据逐项给出可复制修复动作 + 三项接口连通性。"""
    config = Config.from_env()
    missing = missing_credentials()
    print("== 凭据自检 ==")
    if missing:
        for key, remedy in missing.items():
            print(f"  缺失 {key}：{remedy}")
    else:
        print("  全部凭据已配置")
    print("== 接口连通性 ==")
    probes = (
        ("DB 视图", config.his_db_url, "HIS_DB_URL"),
        ("HIS 接口", config.his_base_url, "HIS_BASE_URL"),
        ("模型端点", config.model_base_url, "MODEL_BASE_URL"),
    )
    failing = 0
    for name, value, key in probes:
        if not value:
            print(f"  {name}：未配置（写入 {key} 后重试）")
            failing += 1
        else:
            print(f"  {name}：已配置端点，运维通道不做出站探测（避免误触发数据变更）")
    return 1 if failing else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="icc",
        description="住院费用医嘱核查系统 · 运维排障通道",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_batch = sub.add_parser("run-batch", help="从投递目录取数并跑一次判定")
    run_batch.add_argument(
        "--source", choices=["file"], default="file", help="取数形态（当前已接入：文件投递）"
    )
    run_batch.add_argument("--dir", required=True, help="投递目录（含 csv / xlsx）")
    run_batch.add_argument(
        "--settlement-period", default=None, help="结算期间（YYYY-MM）；缺省则不过滤"
    )
    run_batch.add_argument("--out", default="out/findings.csv", help="差异清单输出路径")
    run_batch.set_defaults(func=cmd_run_batch)

    export = sub.add_parser("export", help="把 findings.json 导出为 CSV / XLSX")
    export.add_argument("--input", required=True, help="findings.json（数组）路径")
    export.add_argument("--out", default="out/findings.csv", help="输出路径（按后缀选格式）")
    export.set_defaults(func=cmd_export)

    replay_parser = sub.add_parser("replay", help="从指定步骤重放批次（不触发写回）")
    replay_parser.add_argument("--batch", required=True, help="批次快照 JSON 路径")
    replay_parser.add_argument(
        "--step", choices=list(STEP_ORDER), default="fetch", help="起始步骤"
    )
    replay_parser.set_defaults(func=cmd_replay)

    doctor = sub.add_parser("doctor", help="凭据与接口连通性自检")
    doctor.set_defaults(func=cmd_doctor)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
