"""配置：全部读环境变量（凭据 + HIS 接口 + 模型端点），无硬编码。

``doctor`` 命令用 :func:`missing_credentials` 逐项报出缺失项与修复动作，
不只报「失败」。脱敏替身只出现在 tests/，不是最终对接方式。
"""

from __future__ import annotations

import os
from dataclasses import dataclass

# 凭据与端点环境变量清单（缺任一由 doctor 显式报出）。
CREDENTIAL_KEYS: tuple[str, ...] = (
    "HIS_DB_URL",
    "HIS_DB_USER",
    "HIS_DB_PASSWORD",
    "HIS_BASE_URL",
    "HIS_API_TOKEN",
    "MODEL_BASE_URL",
    "MODEL_API_KEY",
    "MODEL_NAME",
)

# 每项缺失时的可复制修复动作。
REMEDIES: dict[str, str] = {
    "HIS_DB_URL": "在项目根 .env 写入 HIS_DB_URL=oracle+oracledb://<user>:<pwd>@<host>:<port>/<svc>",
    "HIS_DB_USER": "写入 HIS_DB_USER=<只读账号>",
    "HIS_DB_PASSWORD": "写入 HIS_DB_PASSWORD=<只读账号口令>",
    "HIS_BASE_URL": "写入 HIS_BASE_URL=https://his.intra.example",
    "HIS_API_TOKEN": "写入 HIS_API_TOKEN=<信息科签发的令牌>",
    "MODEL_BASE_URL": "写入 MODEL_BASE_URL=https://model.intra.example/v1",
    "MODEL_API_KEY": "写入 MODEL_API_KEY=<模型端点密钥>",
    "MODEL_NAME": "写入 MODEL_NAME=<模型标识>",
}


@dataclass(frozen=True)
class Config:
    """运行期配置快照（从环境变量读取一次）。"""

    his_db_url: str = ""
    his_db_user: str = ""
    his_db_password: str = ""
    his_base_url: str = ""
    his_api_token: str = ""
    model_base_url: str = ""
    model_api_key: str = ""
    model_name: str = ""
    model_timeout: float = 30.0
    model_max_retries: int = 2

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Config":
        e = env if env is not None else os.environ
        return cls(
            his_db_url=e.get("HIS_DB_URL", ""),
            his_db_user=e.get("HIS_DB_USER", ""),
            his_db_password=e.get("HIS_DB_PASSWORD", ""),
            his_base_url=e.get("HIS_BASE_URL", ""),
            his_api_token=e.get("HIS_API_TOKEN", ""),
            model_base_url=e.get("MODEL_BASE_URL", ""),
            model_api_key=e.get("MODEL_API_KEY", ""),
            model_name=e.get("MODEL_NAME", ""),
            model_timeout=float(e.get("MODEL_TIMEOUT", "30")),
            model_max_retries=int(e.get("MODEL_MAX_RETRIES", "2")),
        )


def missing_credentials(env: dict[str, str] | None = None) -> dict[str, str]:
    """返回缺失凭据项 → 可复制修复动作（doctor 用）。"""
    e = env if env is not None else os.environ
    return {key: REMEDIES[key] for key in CREDENTIAL_KEYS if not e.get(key)}


def mask(value: str) -> str:
    """脱敏显示：只保留首尾各 2 字符，其余打星。"""
    if not value:
        return "<空>"
    if len(value) <= 4:
        return "*" * len(value)
    return value[:2] + "*" * (len(value) - 4) + value[-2:]
