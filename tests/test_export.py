"""T47 导出与打印验收：CSV/XLSX 列序固定、打印含批次号与依据条款列、无患者明细。"""

from __future__ import annotations

from icc.export import (
    FINDING_COLUMNS,
    build_print_text,
    export_findings_csv,
    export_findings_xlsx,
    finding_to_row,
)
from icc.models.enums import ItemState, ResponsibleRole, Severity, SuggestedAction
from icc.models.finding import Finding


def _findings():
    return [
        Finding(
            charge_no="ZD1", encounter_no="IP1", order_no="O1", execution_no="EX1",
            basis_ref="R5@医保违规负面清单.md§4", item_name="项目", amount="20.00",
            label="费用日期不在住院期间", severity=Severity.ERROR,
            suggested_action=SuggestedAction.EXPLAIN,
            responsible_role=ResponsibleRole.收费处经办, state=ItemState.待核查,
        )
    ]


def test_csv_columns_fixed(tmp_path) -> None:
    out = export_findings_csv(_findings(), tmp_path / "f.csv")
    lines = out.read_text(encoding="utf-8-sig").splitlines()
    assert lines[0].split(",") == list(FINDING_COLUMNS)
    assert "ZD1" in lines[1]


def test_xlsx_columns_fixed(tmp_path) -> None:
    from openpyxl import load_workbook
    out = export_findings_xlsx(_findings(), tmp_path / "f.xlsx")
    sheet = load_workbook(out).active
    assert [c.value for c in sheet[1]] == list(FINDING_COLUMNS)
    assert sheet.cell(row=2, column=1).value == "ZD1"


def test_print_text_has_batch_and_basis() -> None:
    text = build_print_text(_findings(), batch_no="B-20261122")
    assert "批次号：B-20261122" in text
    assert "依据条款号" in text and "责任岗位分组小计" in text
    assert "收费处经办：1 条" in text
    assert "合计：1 条" in text


def test_export_no_patient_detail() -> None:
    row = finding_to_row(_findings()[0])
    text = str(row) + build_print_text(_findings())
    for leaked in ("姓名", "身份证", "patient_name", "id_card"):
        assert leaked not in text
