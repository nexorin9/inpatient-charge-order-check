"""T15 CLI 四子命令验收：退出码、产物路径、doctor 缺凭据逐项提示。"""

from __future__ import annotations

import json

from icc.cli import main


def test_four_subcommands_registered() -> None:
    from icc.cli import build_parser
    parser = build_parser()
    # 解析各子命令不抛 SystemExit 即注册成功
    for argv in (
        ["run-batch", "--dir", "x"],
        ["export", "--input", "x.json"],
        ["replay", "--batch", "b.json"],
        ["doctor"],
    ):
        args = parser.parse_args(argv)
        assert args.command in ("run-batch", "export", "replay", "doctor")


def test_doctor_reports_missing_credentials(monkeypatch, capsys) -> None:
    for key in (
        "HIS_DB_URL", "HIS_DB_USER", "HIS_DB_PASSWORD",
        "HIS_BASE_URL", "HIS_API_TOKEN", "MODEL_BASE_URL",
        "MODEL_API_KEY", "MODEL_NAME",
    ):
        monkeypatch.delenv(key, raising=False)
    code = main(["doctor"])
    out = capsys.readouterr().out
    assert code == 1
    for key in ("HIS_DB_URL", "HIS_API_TOKEN", "MODEL_BASE_URL"):
        assert key in out
    assert "写入" in out  # 每项给出可复制修复动作，不只报失败
    assert "DB 视图" in out and "HIS 接口" in out and "模型端点" in out


def test_doctor_all_configured(monkeypatch, capsys) -> None:
    for key, value in (
        ("HIS_DB_URL", "oracle+x://x"), ("HIS_DB_USER", "u"), ("HIS_DB_PASSWORD", "p"),
        ("HIS_BASE_URL", "http://his"), ("HIS_API_TOKEN", "t"),
        ("MODEL_BASE_URL", "http://m"), ("MODEL_API_KEY", "k"), ("MODEL_NAME", "m"),
    ):
        monkeypatch.setenv(key, value)
    assert main(["doctor"]) == 0


def test_export_subcommand(tmp_path, capsys) -> None:
    findings = [
        {
            "charge_no": "ZD1", "encounter_no": "IP1", "basis_ref": "R5@L1",
            "item_name": "项目", "amount": "20.00", "label": "费用日期不在住院期间",
            "severity": "error", "suggested_action": "explain",
            "responsible_role": "billing_clerk", "state": "pending_review",
        }
    ]
    src = tmp_path / "findings.json"
    src.write_text(json.dumps(findings, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out.csv"
    assert main(["export", "--input", str(src), "--out", str(out)]) == 0
    assert out.is_file() and "ZD1" in out.read_text(encoding="utf-8-sig")
    assert "已导出 1 条" in capsys.readouterr().out


def test_replay_subcommand_no_writeback(tmp_path, capsys) -> None:
    snapshot = {"batch_no": "B1", "before": [], "after": []}
    src = tmp_path / "batch.json"
    src.write_text(json.dumps(snapshot), encoding="utf-8")
    assert main(["replay", "--batch", str(src), "--step", "fetch"]) == 0
    out = capsys.readouterr().out
    assert "写回调用 0 次" in out
