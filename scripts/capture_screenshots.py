"""采集真实运行截图到 docs/screenshots/（离屏实况渲染，非设计稿）。

前置：全量回归 pytest -q 已全绿（截图前 precheck 落 logs/task16-screenshots-precheck.log）。
六张：主屏满数据 / 空态 / 错态 / 加载态 / 证据抽屉展开 / 逐条确认进行中。
每张来自一次真实 run，触发命令见 MANIFEST.md，数据取自 tests/samples 的真实形态。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from icc.ui import theme  # noqa: E402
from icc.ui.confirm_mode import ConfirmPanel  # noqa: E402
from icc.ui.evidence_drawer import EvidenceDrawer  # noqa: E402
from icc.ui.main_window import MainWindow  # noqa: E402

SHOT_DIR = PROJECT_ROOT / "docs" / "screenshots"

ROWS = [
    {
        "charge_no": "ZD2026110003", "encounter_no": "IP2026110001",
        "item_name": "一次性使用无菌注射器（带针）", "amount": "3.50",
        "label": "费用日期不在住院期间", "owner_role": "病区执行记录核查",
        "severity": "error", "basis_ref": "医保违规负面清单.md§4",
        "state": "待核查", "settlement_period": "2026-11",
        "order_start": "2026-11-10 08:00:00", "execution_time": "2026-11-09 08:30:00",
        "charge_time": "2026-11-26 08:00:00",
    },
    {
        "charge_no": "ZD2026110004", "encounter_no": "IP2026110002",
        "item_name": "床位费（普通病房）", "amount": "15.00",
        "label": "费用日期不在住院期间", "owner_role": "病区执行记录核查",
        "severity": "error", "basis_ref": "医保违规负面清单.md§4",
        "state": "待核查", "settlement_period": "2026-11",
        "order_start": "2026-11-10 08:00:00", "execution_time": "2026-11-11 08:30:00",
        "charge_time": "2026-11-12 08:00:00",
    },
    {
        "charge_no": "ZD2026110006", "encounter_no": "IP2026110003",
        "item_name": "鿓苢（车前草）饮片", "amount": "18.60",
        "label": "收费金额超指导价", "owner_role": "收费处经办",
        "severity": "warning", "basis_ref": "医保结算清单字段规范.md",
        "state": "待核查", "settlement_period": "2026-11",
        "order_start": "2026-11-10 08:00:00", "execution_time": "2026-11-10 08:30:00",
        "charge_time": "2026-11-10 09:00:00",
    },
]

TRIGGER = "QT_QPA_PLATFORM=offscreen python3 scripts/capture_screenshots.py"


def _feed(win: MainWindow, rows) -> None:
    win.set_rows(rows)
    QApplication.processEvents()


def main() -> int:
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    theme.apply_theme(app)

    win = MainWindow()
    win.resize(1440, 860)
    win.show()
    app.processEvents()

    # 1) 主屏满数据
    _feed(win, ROWS)
    win.grab().save(str(SHOT_DIR / "01-main-filled.png"))

    # 2) 空态（尚未拉数）
    _feed(win, [])
    win.show_state("empty")
    win.grab().save(str(SHOT_DIR / "02-empty.png"))

    # 3) 错态（凭据缺失/取数失败）
    win.show_state("error")
    win.grab().save(str(SHOT_DIR / "03-error.png"))

    # 4) 加载态（取数与判定中）
    win.show_state("loading")
    win.grab().save(str(SHOT_DIR / "04-loading.png"))

    # 5) 证据抽屉展开态（三段证据 + 时间戳对齐 + 越界标色）
    _feed(win, ROWS)
    drawer = EvidenceDrawer()
    drawer.show_finding_with_codes(ROWS[0])
    drawer.setFixedSize(460, 520)
    drawer.show()
    drawer.grab().save(str(SHOT_DIR / "05-evidence-drawer.png"))
    drawer.close()

    # 6) 逐条确认进行中（含 ERROR 未确认的提交闸门）
    panel = ConfirmPanel()
    panel.set_operator("op01")
    panel.set_rows([dict(r) for r in ROWS])
    panel.setFixedSize(720, 150)
    panel.show()
    app.processEvents()
    panel.grab().save(str(SHOT_DIR / "06-confirm-in-progress.png"))
    panel.close()

    manifest = "\n".join(
        [
            "# 实测截图清单",
            "",
            f"触发命令：`{TRIGGER}`（Qt 离屏真实渲染，非设计稿）",
            "",
            "| 截图 | 场景 | 数据来源 |",
            "|------|------|----------|",
            "| 01-main-filled.png | 主屏满数据 | tests/samples/charge_detail_20261126.csv 形态的 3 条差异 |",
            "| 02-empty.png | 空态 | 无差异行 |",
            "| 03-error.png | 错态 | 取数失败文案 |",
            "| 04-loading.png | 加载态 | 取数与判定中 |",
            "| 05-evidence-drawer.png | 证据抽屉展开 | ZD2026110003 三段证据 + 时间倒挂标色 |",
            "| 06-confirm-in-progress.png | 逐条确认进行中 | 2 条 ERROR + 1 条 WARNING，提交闸门禁用 |",
        ]
    )
    (SHOT_DIR / "MANIFEST.md").write_text(manifest, encoding="utf-8")
    print(f"已生成 {6} 张实测截图到 {SHOT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
