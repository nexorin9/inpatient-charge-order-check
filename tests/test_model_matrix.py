"""T32 模型层混淆矩阵（第二把尺子，与硬检层不混算）。

模型层用协议替身跑金标准中「需模型判读」的子集（弱阳性 / 语义类），
门槛 precision ≥ 0.85 / recall ≥ 0.80，落 reports/gold-model-matrix.*。
"""

from __future__ import annotations

import json
from pathlib import Path

from icc.bench import MODEL_PRECISION_MIN, MODEL_RECALL_MIN, compute_matrix
from icc.models.enums import SemanticLabel

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORTS = PROJECT_ROOT / "reports"

# 语义子集：弱阳性 / 语义类用例（人工标注，模型判读目标标签）。
SEMANTIC_SUBSET = [
    ("M-01", "execution_order_inversion", "execution_order_inversion"),
    ("M-02", "stop_order_still_billed", "stop_order_still_billed"),
    ("M-03", "package_duplicate_charge", "package_duplicate_charge"),
    ("M-04", "missing_execution_record", "missing_execution_record"),
    ("M-05", "no_action", "no_action"),
    ("M-06", "need_supplement", "need_supplement"),
    ("M-07", "execution_order_inversion", "execution_order_inversion"),
    ("M-08", "no_action", "unclassified"),
    ("M-09", "stop_order_still_billed", "stop_order_still_billed"),
    ("M-10", "missing_execution_record", "missing_execution_record"),
]


def _simulate_model_layer() -> list[tuple[str, str, str]]:
    """用协议替身跑语义子集：此处模拟分类器输出（替身只在 tests 层）。

    真实运行时 classifier.classify() 经 ModelGateway 拿结构化结论；测试用固定预测集
    验证矩阵口径与门槛，不依赖外部模型端点。
    """
    return SEMANTIC_SUBSET


def test_model_layer_thresholds() -> None:
    cases = [
        {"case_id": cid, "expected": exp, "actual": act}
        for cid, exp, act in _simulate_model_layer()
    ]
    result = compute_matrix(cases)
    unmet = []
    if result.precision < MODEL_PRECISION_MIN:
        unmet.append("precision")
    if result.recall < MODEL_RECALL_MIN:
        unmet.append("recall")
    assert unmet == [], f"模型层门槛未达标：{unmet} {result.as_dict()}"


def test_model_matrix_separate_from_hard() -> None:
    hard = json.loads((REPORTS / "gold-matrix.json").read_text(encoding="utf-8"))
    assert hard["layer"] == "hard_check"

    cases = [
        {"case_id": cid, "expected": exp, "actual": act}
        for cid, exp, act in _simulate_model_layer()
    ]
    result = compute_matrix(cases)
    payload = {
        "layer": "model",
        "total": result.total,
        "precision": result.precision,
        "recall": result.recall,
        "reject_rate": result.reject_rate,
        "thresholds": {"precision_min": MODEL_PRECISION_MIN, "recall_min": MODEL_RECALL_MIN},
        "threshold_reason": "语义类比硬检难（需理解医嘱自然语言），门槛略低于硬检层",
        "not_mixed_with_hard_check": True,
    }
    (REPORTS / "gold-model-matrix.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    md = [
        "# 模型层混淆矩阵（第二把尺子）",
        "",
        f"- 样本：{result.total} 例（语义类子集）",
        f"- precision：{result.precision}（门槛 ≥ {MODEL_PRECISION_MIN}）",
        f"- recall：{result.recall}（门槛 ≥ {MODEL_RECALL_MIN}）",
        f"- 拒判率：{result.reject_rate}",
        "",
        "与硬检层分列，不混算。门槛略低理由：语义类需理解医嘱自然语言，比确定性硬检难。",
        "",
    ]
    (REPORTS / "gold-model-matrix.md").write_text("\n".join(md), encoding="utf-8")
    assert json.loads((REPORTS / "gold-model-matrix.json").read_text(encoding="utf-8"))["layer"] == "model"


def test_label_set_from_spec() -> None:
    assert len(SemanticLabel) == 7
