"""界面七态样式表：默认 / 悬停 / 按下 / 焦点可见 / 禁用 / 加载 / 空与错。

样式真源在 ``theme.qss``（由 ``design-system/tokens.json`` 生成）。本模块**不写任何
色值与字号**，只声明四件事：

* ``STATES``：七态的逻辑键；
* ``STATE_SELECTORS``：每态在 theme.qss 里必须能找到的代表选择器（供自检）；
* ``STATE_TOKENS``：每态用到的令牌路径（供自检：令牌齐全、界面无裸值）;
* ``apply_state()``：把逻辑态写到控件上（QSS ``state`` 属性 + 重新 polish）。

落点约定：

* 悬停 / 按下 / 焦点可见 / 禁用 —— 伪状态（``:hover`` / ``:pressed`` / ``:focus`` /
  ``:disabled``），由 QSS 直接表达，代码侧不写属性；
* 加载 / 空 / 错 —— 属性态（``[state="loading"]`` / ``[state="empty"]`` /
  ``[state="error"]``），代码侧用 ``apply_state()`` 写属性。

文案纪律：空态与错态必须写清「是什么」+「下一步做什么」，不许只写一个「无数据」。
"""

from __future__ import annotations

from typing import Dict, Tuple

#: 七态逻辑键（顺序与 docs/DESIGN.md「七态落到哪里」表一致）。
STATES: Tuple[str, ...] = (
    "default",
    "hover",
    "pressed",
    "focus",
    "disabled",
    "loading",
    "empty_error",
)

#: 每态在 theme.qss 中必须能找到的代表选择器（自检逐条查）。
STATE_SELECTORS: Dict[str, Tuple[str, ...]] = {
    "default": ("QPushButton {",),
    "hover": (":hover",),
    "pressed": (":pressed",),
    "focus": (":focus",),
    "disabled": (":disabled",),
    "loading": ('[state="loading"]',),
    "empty_error": ('[state="empty"]', '[state="error"]'),
}

#: 每态用到的令牌路径（自检：路径必须在 tokens.json 里存在）。
STATE_TOKENS: Dict[str, Tuple[str, ...]] = {
    "default": ("color.surface", "color.text", "color.border-strong"),
    "hover": ("color.row-hover", "color.primary"),
    "pressed": ("color.surface-sunken", "color.primary-pressed"),
    "focus": ("color.ring",),
    "disabled": ("color.surface-muted", "color.text-placeholder"),
    "loading": ("color.primary-muted", "color.text-muted"),
    "empty_error": (
        "color.surface",
        "color.text-muted",
        "color.danger-muted",
        "color.danger",
    ),
}

#: 逻辑态 → QSS ``state`` 属性取值。伪状态（悬停 / 按下 / 焦点）不写属性。
STATE_PROPERTY: Dict[str, str] = {
    "default": "",
    "hover": "",
    "pressed": "",
    "focus": "",
    "disabled": "disabled",
    "loading": "loading",
    "empty_error": "empty",
    "empty": "empty",
    "error": "error",
}

#: ``apply_state()`` 接受的取值。
APPLICABLE_STATES: Tuple[str, ...] = tuple(STATE_PROPERTY)

#: 空 / 错 / 加载三态文案：标题 + 说明 + 下一步动作。
STATE_COPY: Dict[str, Dict[str, str]] = {
    "empty": {
        "title": "尚未拉取今日费用明细",
        "hint": "当前没有差异条目。取数后，每条差异都会带上费用行号与依据条款号。",
        "next": "下一步：在顶部选择结算期间，点「拉今日费用」。",
    },
    "error": {
        "title": "取数失败",
        "hint": "凭据缺失、视图不可用或编码不可判定时批次会显式失败，不会改写任何数据。",
        "next": "下一步：按状态栏提示配置 HIS 凭据后重试。",
    },
    "loading": {
        "title": "正在取数与判定",
        "hint": "已对齐的费用行会逐段显示，不必等全部完成。",
        "next": "下一步：可在托盘图标查看待确认条数。",
    },
}


def selectors_for(state: str) -> Tuple[str, ...]:
    """取某态在 theme.qss 中的代表选择器。"""
    if state not in STATE_SELECTORS:
        raise ValueError(f"未知界面状态：{state}（七态：{', '.join(STATES)}）")
    return STATE_SELECTORS[state]


def tokens_for(state: str) -> Tuple[str, ...]:
    """取某态用到的令牌路径。"""
    if state not in STATE_TOKENS:
        raise ValueError(f"未知界面状态：{state}（七态：{', '.join(STATES)}）")
    return STATE_TOKENS[state]


def apply_state(widget, state: str) -> None:
    """把逻辑态写到控件上：写 ``state`` 属性并重新 polish（否则样式不刷新）。"""
    from PySide6.QtCore import Qt

    if state not in STATE_PROPERTY:
        raise ValueError(
            f"未知界面状态：{state}（可用：{', '.join(APPLICABLE_STATES)}）"
        )
    widget.setProperty("state", STATE_PROPERTY[state])
    # 普通 QWidget 子类默认不画样式表里的背景与边框，须显式打开（Qt 的老坑）。
    widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def copy_for(state: str) -> Dict[str, str]:
    """取某态文案（标题 / 说明 / 下一步动作）。"""
    if state not in STATE_COPY:
        raise ValueError(f"该状态没有文案：{state}（可用：{', '.join(STATE_COPY)}）")
    return dict(STATE_COPY[state])


# ---------------------------------------------------------------- 八态打磨

#: 八态 = 七态 + 动画降级态（reduced-motion：令牌时长整体置 0）。
EIGHT_STATES: Tuple[str, ...] = STATES + ("reduced_motion",)

#: 非阻断反馈文案（状态栏 + 托盘，不打断当前操作）。
#: 确认 / 挂起 / 改判 / 提交结果各有回执，绝不弹模态框打断收费员。
FEEDBACK_COPY: Dict[str, str] = {
    "confirm": "已确认：{charge_no}，写入审计链",
    "suspend": "已挂起：{charge_no}，本条不提交",
    "override": "已改判：{charge_no}，原因已记入审计链",
    "submit_success": "提交成功：回执 {receipt_no}",
    "submit_pending": "待重投：{count} 条，未改动业务状态",
}


def feedback(action: str, **kwargs) -> str:
    """取非阻断反馈文案（供状态栏 / 托盘气泡）。"""
    template = FEEDBACK_COPY.get(action)
    if template is None:
        raise ValueError(f"未知反馈类型：{action}")
    return template.format(**kwargs)


def durations_with_motion(animations_enabled: bool) -> Dict[str, int]:
    """八态的动画降级：关闭动画时令牌时长整体置 0。

    与 theme.motion_durations 同源；此处给状态层一个显式入口供自检。
    """
    from . import theme

    return theme.motion_durations(theme.load_tokens(), animations_enabled)
