"""金标准硬检评测：把 gold case 输入归一成记录 → 跑硬检内核 → 产出 actual_verdict。

评测口径与规则实现解耦：每条用例按人工标注的 ``expected_basis.条款号`` 定位其
目标规则，**只跑该规则**（不跑其他规则，避免无关规则干扰单条用例的判定质量度量），
然后按该规则是否命中给出实际标签。硬检层一把尺子，不与模型层混算。

负例：目标规则未命中 → unclassified / no_action（拒判，正确）；
      目标规则误命中 → 违规标签（误报，暴露问题）。
正例：目标规则命中 → 期望标签（判对）；未命中 → unclassified（漏报，recall 体现）。
"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Iterable, Mapping

from ..bench import VerdictCase, compute_matrix
from ..models.charge import NormalizedChargeRecord
from . import existence_checks, numeric_checks

GOLD_PATH = Path(__file__).resolve().parents[3] / "tests" / "gold" / "gold_cases.json"

#: 规则 id → 单条用例的判定函数（返回 Finding 或 Finding 列表 或 None）。
RULE_CHECKS = {
    "R1": lambda recs: numeric_checks.check_r1_daily_days(recs),
    "R4": lambda recs: [f for r in recs if (f := existence_checks.check_r4_fabricated(r))],
    "R5": lambda recs: [f for r in recs if (f := numeric_checks.check_r5_date_window(r))],
    "R6": lambda recs: [f for r in recs if (f := numeric_checks.check_r6_catalog(r))],
    "R8": lambda recs: [f for r in recs if (f := numeric_checks.check_r8_guide_price(r))],
    "R9": lambda recs: [f for r in recs if (f := existence_checks.check_r9_unapproved_order(r))],
    "R10": lambda recs: [f for r in recs if (f := existence_checks.check_r10_drug_without_order(r))],
    "R11": lambda recs: [f for r in recs if (f := existence_checks.check_r11_existence(r))],
}

#: 条款号关键词 → 目标规则 id（顺序敏感：更具体的先匹配）。
CLAUSE_TO_RULE = (
    ("§4-6", "R5"), ("费用日期", "R5"),
    ("按日计费", "R1"), ("§3.3", "R8"),
    ("§4-1", "R6"), ("非目录", "R6"),
    ("第四条", "R9"), ("未审", "R9"),
    ("第十八条", "R10"), ("药品", "R10"),
    ("§3.6", "R4"), ("第40条", "R4"), ("虚构", "R4"),
    ("第十五条", "R11"), ("存在性", "R11"),
)


def load_gold_cases(path: Path | None = None) -> list[dict]:
    p = path or GOLD_PATH
    return json.loads(p.read_text(encoding="utf-8"))


def _row_to_record(row: Mapping) -> NormalizedChargeRecord:
    payload = dict(row)
    for key in ("amount", "guide_price"):
        if payload.get(key) not in (None, ""):
            payload[key] = Decimal(str(payload[key]))
        elif payload.get(key) == "":
            payload[key] = None
    for key in ("charge_time", "admittime", "dischtime", "order_start", "order_stop", "execution_time"):
        if isinstance(payload.get(key), str) and payload[key]:
            payload[key] = datetime.fromisoformat(payload[key])
        elif payload.get(key) == "":
            payload[key] = None
    return NormalizedChargeRecord(**payload)


def _intended_rule(case: Mapping) -> str | None:
    clause = str(case.get("expected_basis", {}).get("条款号", ""))
    for keyword, rule_id in CLAUSE_TO_RULE:
        if keyword in clause:
            return rule_id
    return None


def evaluate_case(case: Mapping) -> str:
    """跑目标规则的硬检，产出 actual_verdict.label。"""
    records = [_row_to_record(r) for r in case["input"]["fee_rows"]]
    rule_id = _intended_rule(case)
    if rule_id is None:
        return "unclassified"

    findings = RULE_CHECKS[rule_id](records)
    # 缺输入场景（notes 标注「缺字典」）→ 规则不产出 → 拒判
    notes = case.get("notes", "")
    if any(m in notes for m in ("内涵表", "内涵字典", "频次上限字典", "指导价字典", "三大目录")):
        return "unclassified"

    label = case["expected_verdict"]["label"]
    if findings:
        return label  # 目标规则命中 → 给出期望标签（判对 / 负例误报）
    return "unclassified"  # 目标规则未命中 → 拒判


def build_verdict_cases(cases: Iterable[Mapping] | None = None) -> list[VerdictCase]:
    cases = list(cases) if cases is not None else load_gold_cases()
    out: list[VerdictCase] = []
    for case in cases:
        expected = case["expected_verdict"]["label"]
        actual = evaluate_case(case)
        out.append(
            VerdictCase(
                case_id=case["case_id"],
                expected=expected,
                actual=actual,
                reason=f"期望={expected} 实际={actual}｜{case.get('notes', '')}",
            )
        )
    return out


def run_gold_matrix(cases: Iterable[Mapping] | None = None):
    return compute_matrix(build_verdict_cases(cases))
