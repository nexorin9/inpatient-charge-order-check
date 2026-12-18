"""Synthea 风格参数化生成器（固定种子，可重跑）：中国 HIS 形态三源数据。

规模参数化（--patients / --charges），默认 ≥600 例住院、≥5,000 条费用行、跨 2 个结算月。
产出落 tests/stress/ 与 data/（data/ 进 .gitignore）；manifest.json 记录规模、seed、sha256、生成时间。

纪律：生成数据只进 tests/stress/ 作压力与鲁棒性集，**不参与通过判定**，
也不得用其结果声称准确率。内置脏数据比例（生僻字 / 多表头 / 合并单元格 / 空行 / 缺列 / 超长字段）。
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STRESS_DIR = PROJECT_ROOT / "tests" / "stress"
DATA_DIR = PROJECT_ROOT / "data"

RARE_NAMES = ["鿓苢（车前草）饮片", "半夏（法半夏）", "麸炒白术", "燀苦杏仁"]
ITEMS = ["常规诊疗项目", "静脉输液", "床位费", "检查费", "药品费用"]

HEADER = [
    "住院流水号", "费用行号", "医嘱号", "执行记录号", "项目编码", "项目名称", "费用分类",
    "金额", "费用发生时间", "是否按日计费", "是否目录内", "政府最高指导价", "医嘱状态",
    "医嘱开立时间", "医嘱停嘱时间", "执行时间", "入院时间", "出院时间", "结算期间",
]


def generate(patients: int, charges: int, seed: int, out_dir: Path) -> dict:
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[list[str]] = []
    charge_no = 0
    periods = ["2026-10", "2026-11"]
    for p in range(patients):
        admit = datetime(2026, 10, 1) + timedelta(days=rng.randint(0, 55))
        disch = admit + timedelta(days=rng.randint(3, 15))
        period = admit.strftime("%Y-%m")
        encounter = f"IP-STRESS-{seed}-{p:05d}"
        # 向上取整保证总量达到 --charges（含脏行也要够数）
        per_patient = max(1, -(-charges // patients))
        for c in range(per_patient):
            charge_no += 1
            name = rng.choice(ITEMS)
            if rng.random() < 0.03:
                name = rng.choice(RARE_NAMES)
            if rng.random() < 0.01:
                name = name + "（" + "超长描述" * 80 + "）"
            day = admit + timedelta(days=rng.randint(0, (disch - admit).days + 1))
            clean = rng.random() > 0.04  # 4% 脏行
            amount = f"{rng.uniform(3, 300):.2f}"
            row = [
                encounter if c == 0 or rng.random() > 0.2 else "",  # 合并单元格留空
                f"ZD-STRESS-{seed}-{charge_no:06d}",
                f"O-{p}-{c}" if rng.random() > 0.05 else "",
                f"EX-{p}-{c}" if rng.random() > 0.1 else "",
                f"{rng.randint(1000, 9999):04d}",
                name,
                rng.choice(["甲", "乙", "自费"]),
                amount if clean else "金额不可解析",
                day.strftime("%Y-%m-%d 09:00:00"),
                "是" if rng.random() < 0.2 else "否",
                "是" if rng.random() > 0.05 else "否",
                "50.00", "已通过" if rng.random() > 0.05 else "待审核",
                day.strftime("%Y-%m-%d 08:00:00"), "", day.strftime("%Y-%m-%d 08:30:00"),
                admit.strftime("%Y-%m-%d %H:%M:%S"), disch.strftime("%Y-%m-%d %H:%M:%S"),
                period,
            ]
            rows.append(row)
        if rng.random() < 0.02:
            rows.append([])  # 空行

    # 多表头：前两行标题
    csv_path = out_dir / "stress_charges.csv"
    with csv_path.open("w", encoding="gb18030", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["压力集（生成数据，不参与通过判定）"])
        writer.writerow(["seed", str(seed), "patients", str(patients)])
        writer.writerow(HEADER)
        writer.writerows(rows)

    payload = "\n".join(",".join(row) for row in rows if row)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    manifest = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "seed": seed,
        "patients": patients,
        "charge_rows": len(rows),
        "settlement_months": len(periods),
        "sha256": digest,
        "used_for_pass_judgement": False,
        "note": "生成数据只作压力与鲁棒性，不参与通过判定；不得据其声称准确率。",
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="生成中国 HIS 形态压力数据集")
    parser.add_argument("--patients", type=int, default=600)
    parser.add_argument("--charges", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=20261122)
    parser.add_argument("--out", default=str(STRESS_DIR))
    args = parser.parse_args()
    manifest = generate(args.patients, args.charges, args.seed, Path(args.out))
    print(f"已生成：{manifest['charge_rows']} 行 / {manifest['patients']} 例住院 / "
          f"{manifest['settlement_months']} 结算月，sha256={manifest['sha256'][:12]}…")


if __name__ == "__main__":
    main()
