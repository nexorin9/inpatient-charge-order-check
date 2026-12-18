"""取数适配层的统一错误类型。

错误码供程序判断，中文文案直接展示给收费员 / 信息科：**写清错在哪、怎么改**。
错误绝不静默吞掉——尤其「当日未出账」（EMPTY_BATCH）不得被当成「无差异」。
"""

from __future__ import annotations

from dataclasses import dataclass, field


class ErrorCode:
    """适配层错误码（取值封闭）。"""

    COLUMN_MISSING = "COLUMN_MISSING"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    ENCODING_UNDETECTED = "ENCODING_UNDETECTED"
    EMPTY_BATCH = "EMPTY_BATCH"
    TIMEOUT = "TIMEOUT"
    PARTIAL_SUCCESS = "PARTIAL_SUCCESS"
    UNAUTHORIZED = "UNAUTHORIZED"


#: 每类错误的中文说明与修复动作（面向使用者，不面向开发者）。
ERROR_HINTS: dict[str, tuple[str, str]] = {
    ErrorCode.COLUMN_MISSING: (
        "取数来源缺少必需字段",
        "核对导出模板是否与院内 HIS 当前字段规范一致，缺列由信息科补齐映射后重跑。",
    ),
    ErrorCode.PERMISSION_DENIED: (
        "只读账号无权访问该视图",
        "请信息科为该只读账号授予视图 SELECT 权限，或改用文件投递形态。",
    ),
    ErrorCode.ENCODING_UNDETECTED: (
        "文件编码无法判定",
        "请让导出方在文件名或首行注明编码（UTF-8 / GB18030），或另存为 UTF-8 后重投。",
    ),
    ErrorCode.EMPTY_BATCH: (
        "当日未出账，取到 0 条费用明细",
        "确认结算日期是否已出账；若未出账请稍后重跑——本批次不产出「无差异」结论。",
    ),
    ErrorCode.TIMEOUT: (
        "取数超时",
        "缩小结算期间或分病区取数后重跑；连续超时请信息科排查 HIS 接口负载。",
    ),
    ErrorCode.PARTIAL_SUCCESS: (
        "部分取数成功，个别分页失败",
        "已取到的部分照常判定，失败部分已记入待补；请重跑本批次补齐失败分页。",
    ),
    ErrorCode.UNAUTHORIZED: (
        "访问令牌无效或已过期",
        "请信息科更新 HIS_API_TOKEN 环境变量后重跑；本批次未写入任何数据。",
    ),
}


@dataclass
class ChargeAdapterError(Exception):
    """适配层错误。

    Attributes:
        code: 错误码（见 :class:`ErrorCode`）。
        source: 出错来源（视图名 / 文件名 / 端点）。
        missing_columns: 缺失的列名（仅 COLUMN_MISSING 有值）。
        detail: 补充说明。
    """

    code: str
    source: str | None = None
    missing_columns: tuple[str, ...] = field(default_factory=tuple)
    detail: str | None = None

    @property
    def headline(self) -> str:
        """一句话说明「错在哪」。"""
        hint = ERROR_HINTS.get(self.code)
        return hint[0] if hint else self.code

    @property
    def remedy(self) -> str:
        """一句话说明「怎么改」。"""
        hint = ERROR_HINTS.get(self.code)
        return hint[1] if hint else "请联系信息科排查该取数形态。"

    def __str__(self) -> str:
        parts = [f"[{self.code}] {self.headline}"]
        if self.source:
            parts.append(f"来源：{self.source}")
        if self.missing_columns:
            parts.append("缺列：" + "、".join(self.missing_columns))
        if self.detail:
            parts.append(self.detail)
        parts.append("处理方式：" + self.remedy)
        return "；".join(parts)
