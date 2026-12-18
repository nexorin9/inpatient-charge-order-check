"""T8 混淆矩阵计算器验收：三组构造预测集四把尺子正确。"""

from __future__ import annotations

from icc.bench import (
    FALSE_POSITIVE_MAX,
    PRECISION_MIN,
    REJECT_RATE_MIN,
    RECALL_MIN,
    VerdictCase,
    assert_thresholds,
    compute_matrix,
    is_reject,
)


def test_all_correct() -> None:
    cases = [
        VerdictCase("a", "charge_date_out_of_range", "charge_date_out_of_range"),
        VerdictCase("b", "above_guide_price", "above_guide_price"),
        VerdictCase("c", "unclassified", "unclassified"),
        VerdictCase("d", "no_action", "no_action"),
    ]
    result = compute_matrix(cases)
    assert result.precision == 1.0
    assert result.recall == 1.0
    assert result.reject_rate == 1.0
    assert result.false_positive_rate == 0.0
    assert result.unmet == []


def test_all_wrong() -> None:
    # 用「判成另一个具体差异」构造误报（判成 no_action / unclassified 属拒判，不算 claimed）
    cases = [
        VerdictCase("a", "charge_date_out_of_range", "above_guide_price"),
        VerdictCase("b", "above_guide_price", "out_of_catalog"),
        VerdictCase("c", "no_action", "above_guide_price"),
    ]
    result = compute_matrix(cases)
    assert result.recall == 0.0
    assert result.precision == 0.0
    assert result.false_positive_rate == 1.0
    assert result.unmet


def test_mixed_with_rejections() -> None:
    cases = [
        # 应判出 3：2 对 1 拒判
        VerdictCase("p1", "R1", "R1"),
        VerdictCase("p2", "R2", "R2"),
        VerdictCase("p3", "R3", "pending_human"),
        # 应判不出 4：3 拒判
        VerdictCase("n1", "unclassified", "unclassified"),
        VerdictCase("n2", "unclassified", "no_action"),
        VerdictCase("n3", "no_action", "no_action"),
        VerdictCase("n4", "unclassified", "R9"),
        # 正常 2：1 误报
        VerdictCase("z1", "no_action", "no_action"),
        VerdictCase("z2", "no_action", "R5"),
    ]
    result = compute_matrix(cases)
    # positives: tp=2 claimed=2 -> precision=1.0 ; recall=2/3=0.6667
    assert result.precision == 1.0
    assert result.recall == 0.6667
    # negatives = expected∈{unclassified,no_action}: n1,n2,n3,n4,z1,z2 共 6；
    #   rejected = n1(unclass),n2(no_action),n3(no_action),z1(no_action) = 4 -> 0.6667
    assert result.reject_rate == 0.6667
    # no_action expected subset: n3,z1,z2 共 3；误报 z2=R5 -> 1/3=0.3333
    assert result.false_positive_rate == 0.3333


def test_thresholds_match_spec() -> None:
    assert (PRECISION_MIN, RECALL_MIN, REJECT_RATE_MIN, FALSE_POSITIVE_MAX) == (
        0.90, 0.85, 0.80, 0.15
    )


def test_reject_labels() -> None:
    assert is_reject("unclassified")
    assert is_reject("pending_human")
    assert is_reject("pending_writeback")
    assert not is_reject("R1")
    assert not is_reject("no_action")


def test_model_layer_uses_lower_thresholds() -> None:
    from icc.bench import MatrixResult

    r = MatrixResult(precision=0.86, recall=0.81, reject_rate=0.9, false_positive_rate=0.1, total=10)
    assert assert_thresholds(r, model_layer=True) == []
    assert assert_thresholds(r)  # 硬检层 precision 0.86 < 0.90 未达标


def test_accepts_mapping_input() -> None:
    result = compute_matrix([
        {"case_id": "a", "expected": "R1", "actual": "R1"},
        {"case_id": "b", "expected": "no_action", "actual": "no_action"},
    ])
    assert result.total == 2
    assert result.precision == 1.0
