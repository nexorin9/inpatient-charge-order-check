"""模型网关错误语义：连接 3s / 读 30s；4xx 视为配置错不重试；
5xx 与超时指数退避 ≤2 次后抛 ModelUnavailable。
"""

from __future__ import annotations


class ModelError(Exception):
    """模型调用错误基类。"""

    def __init__(self, message: str, *, retriable: bool = False) -> None:
        super().__init__(message)
        self.retriable = retriable


class ModelUnavailable(ModelError):
    """模型服务不可达 / 退避后仍失败。"""

    def __init__(self, message: str) -> None:
        super().__init__(message, retriable=False)


class ModelSchemaError(ModelError):
    """模型输出不符合结构化 schema。"""

    def __init__(self, message: str) -> None:
        super().__init__(message, retriable=True)


class ModelAuthError(ModelError):
    """4xx 配置错误（令牌 / 端点错），不重试。"""

    def __init__(self, message: str) -> None:
        super().__init__(message, retriable=False)


CONNECT_TIMEOUT = 3.0
READ_TIMEOUT = 30.0
MAX_RETRIES = 2
