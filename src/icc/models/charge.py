"""统一内部记录 NormalizedChargeRecord。

三种取数形态（HIS 只读视图 / 文件投递 / 正式接口）必须产出**逐字段相等**的
本结构——它是本产品唯一的汇合点，下游判定内核只认这一种形状。

金额纪律：金额一律 :class:`decimal.Decimal`；**禁止 float 累加**（0.1 + 0.2 必须等于
0.3），float 输入在构造期即被拦下，不等到求和时才炸。
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MissingRequiredField(ValueError):
    """缺少必填字段。

    携带缺失字段名与来源，便于适配层转成 ``COLUMN_MISSING`` 并把列名报给用户。
    """

    def __init__(self, field_name: str, source: str | None = None) -> None:
        self.field_name = field_name
        self.source = source
        where = f"（来源：{source}）" if source else ""
        super().__init__(f"缺少必填字段：{field_name}{where}")


#: 必填字段（条件必填字段不在此列：医嘱号 / 执行记录号 / 指导价 / 医嘱状态与时刻）。
REQUIRED_FIELDS: tuple[str, ...] = (
    "encounter_no",
    "charge_no",
    "item_code",
    "item_name",
    "class_code",
    "amount",
    "charge_time",
    "daily_flag",
    "is_in_catalog",
    "admittime",
    "dischtime",
    "settlement_period",
)


class NormalizedChargeRecord(BaseModel):
    """住院费用明细的统一内部结构。

    字段与产品规格 §2 逐字段对齐；三种取数形态的产出必须逐字段相等。
    """

    model_config = ConfigDict(str_strip_whitespace=False)

    encounter_no: str = Field(description="住院流水号（HIS 权威键，住院登记侧）")
    charge_no: str = Field(description="费用行号（HIS 费用模块权威键）")
    order_no: str | None = Field(default=None, description="医嘱号；缺失或一对多即歧义，不猜")
    execution_no: str | None = Field(default=None, description="执行记录号（辅助键）")
    item_code: str = Field(description="院内价表项目编码")
    item_name: str = Field(description="费用项目名称（原样保留，不截断）")
    class_code: str = Field(description="费用分类（甲 / 乙 / 自费 / 其他）")
    amount: Decimal = Field(description="金额；Decimal，禁止 float 累加")
    charge_time: datetime = Field(description="费用发生时间")
    daily_flag: bool = Field(description="是否按日计费")
    is_in_catalog: bool = Field(description="是否在三大目录内")
    guide_price: Decimal | None = Field(default=None, description="政府最高指导价")
    order_status: str | None = Field(default=None, description="医嘱状态 / 审核状态")
    order_start: datetime | None = Field(default=None, description="医嘱开立时刻")
    order_stop: datetime | None = Field(default=None, description="医嘱停嘱时刻")
    execution_time: datetime | None = Field(default=None, description="护理执行时刻")
    admittime: datetime = Field(description="入院时刻")
    dischtime: datetime = Field(description="出院时刻")
    settlement_period: str = Field(description="结算期间（YYYY-MM）")

    @field_validator("amount", "guide_price", mode="before")
    @classmethod
    def _reject_float(cls, value: object) -> object:
        """金额字段拒绝 float 输入——float 精度损失在这一步就被拦下。"""
        if isinstance(value, float):
            raise ValueError("金额必须使用 Decimal，禁止 float 输入（float 会引入精度误差）")
        return value

    @classmethod
    def from_row(cls, values: dict[str, object], source: str | None = None) -> "NormalizedChargeRecord":
        """由「列名 → 取值」的字典构造记录。

        缺必填字段时抛 :class:`MissingRequiredField`，**不静默填默认值**。
        """
        missing = [name for name in REQUIRED_FIELDS if values.get(name) in (None, "")]
        if missing:
            raise MissingRequiredField(missing[0], source)
        return cls(**values)
