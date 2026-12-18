"""逐条确认模式 + 提交闸门：唯一提交前提 = 收费员逐条点确认。

* 逐条三动作：确认 / 挂起 / 改判（本模块只管交互与闸门，写回在 writeback 包）；
* 提交闸门：存在 ERROR 级未确认条目时，提交按钮 disabled（按钮态，非弹窗），
  按钮旁给出阻断原因摘要（哪几类、几条）；WARNING 级不阻断；
* 进度：已确认 N / 待确认 M；
* 每次确认写审计链（谁、何时、哪条）—— 由 confirm_item 返回审计事件，调用方落库。

本模块不弹任何模态确认框：ERROR 未确认时直接是按钮态，不打断当前操作。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import states

# 条目列键（与主屏 table_model 对齐）。
KEY_CHARGE_NO = "charge_no"
KEY_SEVERITY = "severity"
KEY_STATE = "state"
KEY_LABEL = "label"

CONFIRMED_STATE = "待确认"
SUSPENDED_STATE = "已挂起"


@dataclass(frozen=True)
class AuditEvent:
    """一次确认动作的审计事件（调用方写进 batch.audit）。"""

    charge_no: str
    action: str
    operator_code: str
    before_state: str
    after_state: str


@dataclass(frozen=True)
class GateStatus:
    """提交闸门判定结果。"""

    can_submit: bool
    blocking_count: int
    blocking_categories: Dict[str, int]
    confirmed_count: int
    pending_count: int

    @property
    def reason(self) -> str:
        """按钮旁的阻断原因摘要（哪几类、几条）。"""
        if self.can_submit:
            return "全部 ERROR 级条目已确认，可提交"
        parts = [f"{name} {count} 条" for name, count in sorted(self.blocking_categories.items())]
        return f"ERROR 未确认 {self.blocking_count} 条：{'、'.join(parts)}"


def evaluate_gate(rows: List[Dict]) -> GateStatus:
    """按严重度与确认态判定闸门：仅 ERROR 未确认阻断；WARNING 放行。"""
    blocking: Dict[str, int] = {}
    confirmed = 0
    pending = 0
    for row in rows:
        is_confirmed = row.get(KEY_STATE) == CONFIRMED_STATE
        if is_confirmed:
            confirmed += 1
            continue
        pending += 1
        if str(row.get(KEY_SEVERITY, "")).lower() == "error":
            category = str(row.get(KEY_LABEL, "未分类"))
            blocking[category] = blocking.get(category, 0) + 1
    total_block = sum(blocking.values())
    return GateStatus(
        can_submit=total_block == 0 and len(rows) > 0,
        blocking_count=total_block,
        blocking_categories=blocking,
        confirmed_count=confirmed,
        pending_count=pending,
    )


class ConfirmPanel(QWidget):
    """逐条确认操作条 + 提交闸门（挂在表格上方或状态栏旁）。"""

    confirmed = Signal(str, str)  # charge_no, operator_code
    suspended = Signal(str)
    override_requested = Signal(str)
    submitted = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("iccConfirmPanel")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        top = QHBoxLayout()
        self.progress = QProgressBar(self)
        self.progress.setObjectName("iccConfirmProgress")
        self.progress.setProperty("variant", "line")
        top.addWidget(self.progress, 1)

        self.progress_label = QLabel("已确认 0 / 待确认 0")
        self.progress_label.setProperty("role", "caption")
        top.addWidget(self.progress_label)
        layout.addLayout(top)

        actions = QHBoxLayout()
        self.confirm_button = QPushButton("确认")
        self.confirm_button.setObjectName("iccConfirmButton")
        self.confirm_button.setProperty("variant", "secondary")
        self.suspend_button = QPushButton("挂起")
        self.suspend_button.setObjectName("iccSuspendButton")
        self.suspend_button.setProperty("variant", "ghost")
        self.override_button = QPushButton("改判")
        self.override_button.setObjectName("iccOverrideButton")
        self.override_button.setProperty("variant", "ghost")
        for button in (self.confirm_button, self.suspend_button, self.override_button):
            actions.addWidget(button)
        actions.addStretch(1)

        self.submit_button = QPushButton("提交处置单")
        self.submit_button.setObjectName("iccSubmitButton")
        self.submit_button.setProperty("variant", "primary")
        actions.addWidget(self.submit_button)
        layout.addLayout(actions)

        self.reason_label = QLabel("")
        self.reason_label.setObjectName("iccGateReason")
        self.reason_label.setProperty("role", "caption")
        layout.addWidget(self.reason_label)

        self._rows: List[Dict] = []
        self._audit: List[AuditEvent] = []
        self._operator_code = ""

        self.confirm_button.clicked.connect(self._on_confirm)
        self.suspend_button.clicked.connect(self._on_suspend)
        self.override_button.clicked.connect(self._on_override)
        self.submit_button.clicked.connect(self._on_submit)

    # ---------------------------------------------------------------- 状态

    def set_rows(self, rows: List[Dict]) -> None:
        self._rows = [dict(r) for r in rows]
        self._selected_charge_no = self._rows[0].get(KEY_CHARGE_NO) if self._rows else None
        self.refresh()

    def set_operator(self, operator_code: str) -> None:
        self._operator_code = operator_code

    def select(self, charge_no: str) -> None:
        self._selected_charge_no = charge_no

    def selected_charge_no(self) -> Optional[str]:
        return getattr(self, "_selected_charge_no", None)

    def gate(self) -> GateStatus:
        return evaluate_gate(self._rows)

    def refresh(self) -> None:
        """按当前行重算闸门：禁用提交按钮是按钮态，不弹窗。"""
        status = self.gate()
        total = len(self._rows)
        self.progress.setMaximum(total)
        self.progress.setValue(status.confirmed_count)
        self.progress_label.setText(
            f"已确认 {status.confirmed_count} / 待确认 {status.pending_count}"
        )
        self.submit_button.setEnabled(status.can_submit)
        self.reason_label.setText(status.reason)
        # 阻断态写 state 属性（QSS 语义色），不弹窗
        states.apply_state(self, "error" if not status.can_submit and total else "default")

    # ---------------------------------------------------------------- 动作

    def _row_by_charge(self, charge_no: Optional[str]) -> Optional[Dict]:
        if charge_no is None:
            return None
        return next(
            (r for r in self._rows if r.get(KEY_CHARGE_NO) == charge_no), None
        )

    def _on_confirm(self) -> None:
        row = self._row_by_charge(self.selected_charge_no())
        if row is None:
            return
        before = str(row.get(KEY_STATE, "待核查"))
        row[KEY_STATE] = CONFIRMED_STATE
        self._audit.append(
            AuditEvent(
                charge_no=str(row[KEY_CHARGE_NO]),
                action="confirm",
                operator_code=self._operator_code,
                before_state=before,
                after_state=CONFIRMED_STATE,
            )
        )
        self.confirmed.emit(str(row[KEY_CHARGE_NO]), self._operator_code)
        self.refresh()

    def _on_suspend(self) -> None:
        row = self._row_by_charge(self.selected_charge_no())
        if row is None:
            return
        before = str(row.get(KEY_STATE, "待核查"))
        row[KEY_STATE] = SUSPENDED_STATE
        self._audit.append(
            AuditEvent(
                charge_no=str(row[KEY_CHARGE_NO]),
                action="suspend",
                operator_code=self._operator_code,
                before_state=before,
                after_state=SUSPENDED_STATE,
            )
        )
        self.suspended.emit(str(row[KEY_CHARGE_NO]))
        self.refresh()

    def _on_override(self) -> None:
        charge_no = self.selected_charge_no()
        if charge_no is not None:
            self.override_requested.emit(charge_no)

    def _on_submit(self) -> None:
        # 闸门由按钮态保证；这里再守一次（防止绕过 UI 直接触发信号）
        if self.gate().can_submit:
            self.submitted.emit()

    def audit_events(self) -> List[AuditEvent]:
        """确认动作审计事件（供调用方写批次的 audit_log）。"""
        return list(self._audit)
