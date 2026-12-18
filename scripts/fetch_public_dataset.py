"""公开样例获取脚本（按 research.md §4 短名单）：断网/凭据受限时降级本地合成。

短名单：PhysioNet Demo（MIMIC-III/IV）、Synthea 样例、CBLUE / CHIP 中文评测集。
口径纪律：外部集产物不入库（data/ 进 .gitignore），口径一律不采用——外部集只用于
adapter 脏数据鲁棒性与「执行记录缺失 ≠ 未执行」的告警校准。
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

SHORTLIST = {
    "physionet_mimic_demo": "https://physionet.org/content/mimiciii-demo/1.4/",
    "synthea_sample": "https://synthetichealth.github.io/synthea-sample-data/",
    "cbue": "https://github.com/CBLUE-Team/CBLUE",
}

FETCH_TIMEOUT = 5  # 秒；断网快速降级


def try_fetch(name: str, url: str) -> dict:
    """尝试获取公开样例；成功记录来源与 sha256，失败返回降级原因。"""
    try:
        with urllib.request.urlopen(url, timeout=FETCH_TIMEOUT) as resp:
            data = resp.read(4096)
        import hashlib
        return {"name": name, "url": url, "status": "ok", "sha256_prefix": hashlib.sha256(data).hexdigest()[:16]}
    except Exception as exc:  # 断网 / 凭据受限 / 超时
        return {"name": name, "url": url, "status": "degraded", "reason": f"{type(exc).__name__}: {exc}"}


def main() -> None:
    parser = argparse.ArgumentParser(description="尝试获取公开样例，断网降级本地合成")
    parser.add_argument("--offline", action="store_true", help="强制走降级路径（便于自检）")
    args = parser.parse_args()
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    results = []
    if args.offline:
        results = [
            {"name": name, "url": url, "status": "degraded", "reason": "offline 参数强制降级"}
            for name, url in SHORTLIST.items()
        ]
    else:
        for name, url in SHORTLIST.items():
            results.append(try_fetch(name, url))

    degraded = all(r["status"] == "degraded" for r in results)
    if degraded:
        from make_dataset import generate
        manifest = generate(600, 5000, 20261122, PROJECT_ROOT / "tests" / "stress")
        fallback = "全部外部源不可达，已降级为本地固定种子合成（seed=20261122）"
    else:
        manifest = None
        fallback = ""

    report = {
        "shortlist": results,
        "all_degraded": degraded,
        "fallback": fallback,
        "local_manifest": manifest,
        "disclaimer": "外部集口径不采用（美国 ICU 数据 ≠ 中国 HIS）；只用于脏数据鲁棒性校准，产物不入库。",
    }
    (DATA_DIR / "public_dataset_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(fallback or "已获取部分公开样例；详见 data/public_dataset_report.json")


if __name__ == "__main__":
    main()
