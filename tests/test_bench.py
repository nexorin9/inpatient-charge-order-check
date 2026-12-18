"""T48 benchmark 验收：耗时与差异条数由脚本计算、改样例随之变化、能力边界四项。"""

from __future__ import annotations

import json

from icc.bench import (
    CAPABILITY_EDGE,
    VerdictCase,
    benchmark,
    human_minutes_for,
    product_minutes_for,
)


def test_benchmark_produces_json(tmp_path) -> None:
    cases = [
        VerdictCase("G1", "费用日期越界", "费用日期越界"),
        VerdictCase("G2", "正常不予处理", "unclassified"),
    ]
    out = tmp_path / "bench.json"
    report = benchmark(cases, out_path=out)
    assert out.is_file()
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data == report
    assert data["minutes"]["human_baseline"] > data["minutes"]["product"]
    assert "missed" in data["differences"] and "false_positive" in data["differences"]
    assert len(data["capability_edge"]) == 4


def test_numbers_change_with_case_count(tmp_path) -> None:
    small = benchmark([VerdictCase("G1", "x", "x")], out_path=tmp_path / "s.json")
    large = benchmark(
        [VerdictCase(f"G{i}", "x", "x") for i in range(50)],
        out_path=tmp_path / "l.json",
    )
    assert large["minutes"]["human_baseline"] > small["minutes"]["human_baseline"]
    assert large["minutes"]["product"] > small["minutes"]["product"]
    assert large["case_count"] == 50


def test_capability_boundary_four_items(tmp_path) -> None:
    report = benchmark([], out_path=tmp_path / "e.json")
    boundary = report["capability_boundary"]
    assert all(boundary[k] for k in ("classify", "cite_basis", "submittable", "assign_role"))
    assert len(CAPABILITY_EDGE) == 4
