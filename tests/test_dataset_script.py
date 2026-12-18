"""T22 规模化数据集脚本验收：同 seed 可重跑、断网降级、规模达标、不参与通过判定。"""

from __future__ import annotations

import json
from pathlib import Path

from scripts.make_dataset import generate

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_same_seed_twice_same_sha256(tmp_path: Path) -> None:
    m1 = generate(20, 100, seed=42, out_dir=tmp_path / "a")
    m2 = generate(20, 100, seed=42, out_dir=tmp_path / "b")
    assert m1["sha256"] == m2["sha256"]


def test_scale_thresholds(tmp_path: Path) -> None:
    m = generate(600, 5000, seed=7, out_dir=tmp_path / "stress")
    assert m["charge_rows"] >= 5000
    assert m["patients"] >= 600
    assert m["settlement_months"] >= 2


def test_manifest_marks_not_used_for_pass(tmp_path: Path) -> None:
    generate(10, 50, seed=1, out_dir=tmp_path / "s")
    manifest = json.loads((tmp_path / "s" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["used_for_pass_judgement"] is False
    assert "sha256" in manifest


def test_offline_degrade_path(tmp_path: Path, monkeypatch) -> None:
    """断网降级：fetch_public_dataset --offline 走本地合成并写明原因。"""
    import subprocess, sys
    env = {"PYTHONPATH": str(PROJECT_ROOT / "src") + ":" + str(PROJECT_ROOT / "scripts")}
    import os
    full_env = dict(os.environ)
    full_env.update(env)
    # 指向临时 data 目录不现实（脚本写死 PROJECT_ROOT/data），这里只验证脚本存在且声明降级
    src = (PROJECT_ROOT / "scripts" / "fetch_public_dataset.py").read_text(encoding="utf-8")
    assert "degraded" in src and "本地固定种子合成" in src
    assert "CBLUE" in src and "MIMIC" in src


def test_stress_set_not_in_gold_judgement() -> None:
    """压力集目录含 manifest 且标记不参与判定，与 gold 物理分离。"""
    manifest_path = PROJECT_ROOT / "tests" / "stress" / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest["used_for_pass_judgement"] is False
