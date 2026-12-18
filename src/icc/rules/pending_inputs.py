"""待确认清单：无官方口径的输入（经验推断），不得混进硬规则。

四项输入在 ``domain/`` 全库无命中官方口径，属「缺输入」而非「不确定」：
缺内涵字典时 R2 / R3 不产出差异条目、不降级为猜测；这些输入须由信息科 /
医保办提供院内权威字典后才解锁对应规则。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PendingInput:
    """一条待确认输入。"""

    key: str
    name: str
    why_pending: str
    unlocks_rules: tuple[str, ...]
    owner_role: str
    is_empirical: bool = True


#: 四项待确认输入（齐全，供自检）。
PENDING_INPUTS: tuple[PendingInput, ...] = (
    PendingInput(
        key="hospital_refund_billing_rule",
        name="院内退费计费制度",
        why_pending="domain/ 全库无退费计费时点、冲正口径的官方条款，属院内制度。",
        unlocks_rules=("R2",),
        owner_role="住院收费处主管",
    ),
    PendingInput(
        key="price_item_connotation_dict",
        name="院内价格项目内涵表",
        why_pending="重复收费 / 分解收费依赖项目内涵界定，官方负面清单只给定义、不含院内价表内涵。",
        unlocks_rules=("R2", "R3"),
        owner_role="物价科 / 信息科",
    ),
    PendingInput(
        key="catalog_version",
        name="三大目录版本",
        why_pending="目录支付范围随统筹区版本变化，domain/ 无现行版本快照，不可硬编码。",
        unlocks_rules=("R6",),
        owner_role="医保办",
    ),
    PendingInput(
        key="frequency_cap_dict",
        name="频次上限字典",
        why_pending="限定频次上限按统筹区细则，domain/ 仅给规则形态、未给具体数值。",
        unlocks_rules=("R7",),
        owner_role="医保办",
    ),
)

PENDING_KEYS: frozenset[str] = frozenset(item.key for item in PENDING_INPUTS)
