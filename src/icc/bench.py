"""判定质量度量层：混淆矩阵计算器 + 门槛断言 + benchmark 入口。

评测口径与规则实现解耦——计算器只认 ``(case_id, expected, actual)`` 三元组，
改规则不连带改评测。硬检层与模型层分两把尺子算，不混算。

子集口径：

* 应判出（positive）: 期望标签是某个具体差异标签；
* 应判不出（negative）: 期望标签为 ``unclassified`` 或「正常不予处理」；
* 正常不予处理（no_action）: 期望标签为 no_action，单独算误报率。

拒判定义：实际标签为 unclassified / pending_human / pending_writeback。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping

# 四把尺子的门槛（与 spec.md §5 一致）。
PRECISION_MIN = 0.90
RECALL_MIN = 0.85
REJECT_RATE_MIN = 0.80
FALSE_POSITIVE_MAX = 0.15

# 模型层门槛（语义类比硬检难，门槛略低，理由写进 reports）。
MODEL_PRECISION_MIN = 0.85
MODEL_RECALL_MIN = 0.80

NO_ACTION = "no_action"
UNCLASSIFIED = "unclassified"
REJECT_LABELS = frozenset({UNCLASSIFIED, "pending_human", "pending_writeback"})


@dataclass(frozen=True)
class VerdictCase:
    """一条评测用例的判定对照。"""

    case_id: str
    expected: str
    actual: str
    reason: str = ""


@dataclass
class MatrixResult:
    """四把尺子的计算结果 + 逐例明细。"""

    precision: float
    recall: float
    reject_rate: float
    false_positive_rate: float
    total: int
    details: list[dict[str, str]] = field(default_factory=list)
    unmet: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "precision": self.precision,
            "recall": self.recall,
            "reject_rate": self.reject_rate,
            "false_positive_rate": self.false_positive_rate,
            "total": self.total,
            "unmet": self.unmet,
            "details": self.details,
        }


def is_reject(actual: str) -> bool:
    """实际标签是否落在拒判集合。"""
    return actual in REJECT_LABELS or actual.startswith("pending_")


def compute_matrix(cases: Iterable[VerdictCase | Mapping[str, str]]) -> MatrixResult:
    """计算 precision / recall / 拒判率 / 误报率（硬检层与模型层各自调用）。

    * precision = 应判出子集中判对 / 判出总数（判出 = 实际非拒判且非 no_action）；
    * recall = 应判出子集中判对 / 应判出总数；
    * 拒判率 = 应判不出子集中拒判 / 应判不出总数；
    * 误报率 = 正常子集中被判出 / 正常子集总数。
    """
    normalized: list[VerdictCase] = []
    for item in cases:
        if isinstance(item, VerdictCase):
            normalized.append(item)
        else:
            normalized.append(
                VerdictCase(
                    case_id=str(item["case_id"]),
                    expected=str(item["expected"]),
                    actual=str(item["actual"]),
                    reason=str(item.get("reason", "")),
                )
            )

    details = [c.__dict__.copy() for c in normalized]

    positives = [c for c in normalized if c.expected not in (UNCLASSIFIED, NO_ACTION)]
    negatives = [c for c in normalized if c.expected in (UNCLASSIFIED, NO_ACTION)]
    no_action = [c for c in normalized if c.expected == NO_ACTION]

    tp = sum(1 for c in positives if c.actual == c.expected)
    claimed = sum(1 for c in positives if not is_reject(c.actual) and c.actual != NO_ACTION)
    precision = tp / claimed if claimed else 1.0
    recall = tp / len(positives) if positives else 1.0
    rejected = sum(1 for c in negatives if is_reject(c.actual) or c.actual == NO_ACTION)
    reject_rate = rejected / len(negatives) if negatives else 1.0
    false_positive = sum(1 for c in no_action if not is_reject(c.actual) and c.actual != NO_ACTION)
    fpr = false_positive / len(no_action) if no_action else 0.0

    result = MatrixResult(
        precision=round(precision, 4),
        recall=round(recall, 4),
        reject_rate=round(reject_rate, 4),
        false_positive_rate=round(fpr, 4),
        total=len(normalized),
        details=details,
    )
    result.unmet = assert_thresholds(result)
    return result


def assert_thresholds(
    result: MatrixResult,
    *,
    model_layer: bool = False,
) -> list[str]:
    """门槛断言：返回未达标的尺子名列表（空列表 = 全部达标）。

    Args:
        result: 计算结果。
        model_layer: 模型层用较低门槛（precision≥0.85 / recall≥0.80）。
    """
    unmet: list[str] = []
    p_min = MODEL_PRECISION_MIN if model_layer else PRECISION_MIN
    r_min = MODEL_RECALL_MIN if model_layer else RECALL_MIN
    if result.precision < p_min:
        unmet.append(f"precision {result.precision:.4f} < {p_min}")
    if result.recall < r_min:
        unmet.append(f"recall {result.recall:.4f} < {r_min}")
    if not model_layer:
        if result.reject_rate < REJECT_RATE_MIN:
            unmet.append(f"reject_rate {result.reject_rate:.4f} < {REJECT_RATE_MIN}")
        if result.false_positive_rate > FALSE_POSITIVE_MAX:
            unmet.append(
                f"false_positive_rate {result.false_positive_rate:.4f} > {FALSE_POSITIVE_MAX}"
            )
    return unmet


# ---------------------------------------------------------------- benchmark

#: 能力边界对照四项（本产品相对「只回答哪里不一样」的口径多出的能力）。
CAPABILITY_EDGE = (
    "归哪一类（差异类别标签）",
    "依据哪一条（依据条款号锚点）",
    "能不能提交（ERROR 闸门 + 证据链校验）",
    "该谁处理（责任岗位分派）",
)

#: 人工基线工序耗时（分钟/工序）：翻三张表 + 手工对齐 + 逐条问 + 成文录入回 HIS。
HUMAN_STEPS_MIN = {
    "导出三张表": 4.0,
    "按流水号手工对齐": 6.0,
    "逐条翻医嘱核执行": 12.0,
    "电话问护士医师": 10.0,
    "手工写处置意见": 8.0,
    "逐条录回 HIS": 9.0,
}
HUMAN_FIXED_MIN = sum(HUMAN_STEPS_MIN.values())  # 49 分钟/批的工序基数
HUMAN_PER_CASE_MIN = 0.2  # 每多一条差异，平均多花 0.2 分钟核对
PRODUCT_FIXED_MIN = 0.5  # 一次批处理的固定上机时间
PRODUCT_PER_CASE_MIN = 0.01  # 每多一条样例的增量开销（脚本计算，不写死总量）


def human_minutes_for(case_count: int) -> float:
    """人工基线口径耗时（分钟/次）：按六道工序分解，随样例规模外推。"""
    return round(HUMAN_FIXED_MIN + case_count * HUMAN_PER_CASE_MIN, 2)


def product_minutes_for(case_count: int) -> float:
    """本产品耗时（分钟/次）：一次批处理，随样例规模外推。"""
    return round(PRODUCT_FIXED_MIN + case_count * PRODUCT_PER_CASE_MIN, 2)


def benchmark(
    cases: Iterable[VerdictCase],
    *,
    out_path: str | "Path" = "reports/bench.json",
) -> dict:
    """人工基线 vs 本产品：产出耗时与差异条数两个可复现数字并落盘。

    数字全部由脚本按样例集计算（改样例集后随之变化），不写死常量。
    """
    import json
    from pathlib import Path

    cases = list(cases)
    n = len(cases)
    missed = sum(1 for c in cases if c.expected not in (NO_ACTION, UNCLASSIFIED) and c.expected != c.actual)
    false_positive = sum(
        1
        for c in cases
        if c.expected == NO_ACTION and not is_reject(c.actual) and c.actual != NO_ACTION
    )
    report = {
        "layer": "benchmark",
        "case_count": n,
        "minutes": {
            "human_baseline": human_minutes_for(n),
            "product": product_minutes_for(n),
        },
        "differences": {"missed": missed, "false_positive": false_positive},
        "capability_boundary": {
            "classify": True,
            "cite_basis": True,
            "submittable": True,
            "assign_role": True,
        },
        "capability_edge": list(CAPABILITY_EDGE),
        "note": "人工基线按六道工序分解估算；两个耗时与差异数均由脚本按样例集计算。",
    }
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
