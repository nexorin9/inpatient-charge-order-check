"""T26 硬检金标准全量矩阵：四把尺子达标 + reports/gold-matrix.* 落盘。"""

from __future__ import annotations

import json
from pathlib import Path

from icc.bench import (
    FALSE_POSITIVE_MAX,
    PRECISION_MIN,
    REJECT_RATE_MIN,
    RECALL_MIN,
)
from icc.rules.gold_eval import build_verdict_cases, run_gold_matrix

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORTS = PROJECT_ROOT / "reports"


def test_gold_matrix_all_thresholds() -> None:
    result = run_gold_matrix()
    assert result.total == 52
    assert result.precision >= PRECISION_MIN, result.unmet
    assert result.recall >= RECALL_MIN, result.unmet
    assert result.reject_rate >= REJECT_RATE_MIN, result.unmet
    assert result.false_positive_rate <= FALSE_POSITIVE_MAX, result.unmet
    assert result.unmet == []


def test_write_gold_matrix_reports() -> None:
    result = run_gold_matrix()
    verdicts = build_verdict_cases()
    REPORTS.mkdir(exist_ok=True)

    payload = {
        "layer": "hard_check",
        "total": result.total,
        "precision": result.precision,
        "recall": result.recall,
        "reject_rate": result.reject_rate,
        "false_positive_rate": result.false_positive_rate,
        "thresholds": {
            "precision_min": PRECISION_MIN, "recall_min": RECALL_MIN,
            "reject_rate_min": REJECT_RATE_MIN, "false_positive_max": FALSE_POSITIVE_MAX,
        },
        "unmet": result.unmet,
        "misclassified": [
            {"case_id": v.case_id, "expected": v.expected, "actual": v.actual, "reason": v.reason}
            for v in verdicts if v.expected != v.actual
        ],
    }
    (REPORTS / "gold-matrix.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    md = [
        "# 硬检层金标准混淆矩阵",
        "",
        f"- 样本：{result.total} 例（正 24 / 负 28）",
        f"- precision：{result.precision}（门槛 ≥ {PRECISION_MIN}）",
        f"- recall：{result.recall}（门槛 ≥ {RECALL_MIN}）",
        f"- 拒判率：{result.reject_rate}（门槛 ≥ {REJECT_RATE_MIN}）",
        f"- 误报率：{result.false_positive_rate}（门槛 ≤ {FALSE_POSITIVE_MAX}）",
        "",
        "## 逐例误判明细",
        "",
        "| case_id | 期望 | 实际 | 说明 |",
        "|---|---|---|---|",
    ]
    for item in payload["misclassified"]:
        md.append(f"| {item['case_id']} | {item['expected']} | {item['actual']} | {item['reason'][:60]} |")
    md.append("")
    (REPORTS / "gold-matrix.md").write_text("\n".join(md), encoding="utf-8")

    assert (REPORTS / "gold-matrix.json").exists()
    assert (REPORTS / "gold-matrix.md").exists()
    saved = json.loads((REPORTS / "gold-matrix.json").read_text(encoding="utf-8"))
    assert saved["precision"] >= PRECISION_MIN
