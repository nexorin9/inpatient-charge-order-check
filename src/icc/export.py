"""差异清单导出。

列序固定，供收费处与科务会直接对账。导出内容只含实体键与依据号，
**不含患者可识别明细**；金额按两位小数输出，不做 float 累加。
"""

from __future__ import annotations

import csv
from pathlib import Path

from .models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from .models.finding import Finding

#: 差异清单列序（固定）。
FINDING_COLUMNS: tuple[str, ...] = (
    "费用行号",
    "住院流水号",
    "医嘱号",
    "执行记录号",
    "项目名称",
    "金额",
    "差异类别",
    "责任岗位",
    "严重度",
    "依据条款号",
    "建议处置",
    "状态",
)


def _enum_text(value: object) -> str:
    """枚举取中文文本；非枚举取字符串。"""
    if isinstance(value, (ItemState, ResponsibleRole, Severity, SuggestedAction)):
        return value.name
    return str(value)


def finding_to_row(finding: Finding) -> dict[str, str]:
    """一条结论 → 一行固定列序的字典。"""
    return {
        "费用行号": finding.charge_no,
        "住院流水号": finding.encounter_no,
        "医嘱号": finding.order_no or "",
        "执行记录号": finding.execution_no or "",
        "项目名称": finding.item_name,
        "金额": finding.amount,
        "差异类别": finding.label,
        "责任岗位": _enum_text(finding.responsible_role),
        "严重度": _enum_text(finding.severity),
        "依据条款号": finding.basis_ref,
        "建议处置": _enum_text(finding.suggested_action),
        "状态": _enum_text(finding.state),
    }


def export_findings_xlsx(findings: list[Finding], out_path: str | Path) -> Path:
    """把差异清单写成 XLSX（列序与 CSV 一致）。"""
    from openpyxl import Workbook

    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "差异清单"
    sheet.append(list(FINDING_COLUMNS))
    for finding in findings:
        row = finding_to_row(finding)
        sheet.append([row[column] for column in FINDING_COLUMNS])
    workbook.save(path)
    return path


def build_print_text(
    findings: list[Finding], *, batch_no: str = "—"
) -> str:
    """可打印差异清单的纯文本（含批次号、责任岗位分组小计、依据条款列）。

    用纯文本承载打印内容，QTextDocument / QPrinter 直接消费；不含患者可识别明细。
    """
    lines = [
        "住院费用与医嘱差异清单",
        f"批次号：{batch_no}",
        "",
        "费用行号 | 住院流水号 | 项目 | 金额 | 差异类别 | 责任岗位 | 严重度 | 依据条款号 | 建议处置 | 状态",
    ]
    from collections import Counter

    role_totals: Counter[str] = Counter()
    for finding in findings:
        row = finding_to_row(finding)
        role_totals[row["责任岗位"]] += 1
        lines.append(
            " | ".join(
                row[column]
                for column in (
                    "费用行号", "住院流水号", "项目名称", "金额", "差异类别",
                    "责任岗位", "严重度", "依据条款号", "建议处置", "状态",
                )
            )
        )
    lines.append("")
    lines.append("责任岗位分组小计：")
    for role, count in sorted(role_totals.items()):
        lines.append(f"  {role}：{count} 条")
    lines.append(f"合计：{len(findings)} 条")
    return "\n".join(lines)


def print_findings_pdf(
    findings: list[Finding], out_path: str | Path, *, batch_no: str = "—"
) -> Path:
    """经 QTextDocument + QPrinter 输出可打印版（交科长签字）。"""
    from PySide6.QtGui import QTextDocument
    from PySide6.QtPrintSupport import QPrinter

    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    document = QTextDocument()
    document.setPlainText(build_print_text(findings, batch_no=batch_no))
    printer = QPrinter(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(path))
    document.print_(printer)
    return path


def export_findings_csv(findings: list[Finding], out_path: str | Path) -> Path:
    """把差异清单写成 CSV。

    Args:
        findings: 结论列表。
        out_path: 输出路径（父目录不存在则创建）。

    Returns:
        实际写出的路径。
    """
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(FINDING_COLUMNS))
        writer.writeheader()
        for finding in findings:
            writer.writerow(finding_to_row(finding))
    return path
