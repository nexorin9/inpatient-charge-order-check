"""证据抽屉：三段可折叠证据 + 三枚时间戳上下对齐 + 越界标色 + 240ms 进出。

一段差异能否当场看清，决定核查类产品的体验。三段证据（费用行 / 医嘱行 /
执行记录行）各自可折叠，开立 / 执行 / 收费三枚时间戳同列对齐；
时间倒挂、跨月结算、缺执行记录用语义色标出（取自令牌，不写裸色值）。

进出动画走 motion.duration-3（240ms），受「关闭动画」开关控制 —— 等价于
prefers-reduced-motion 降级（时长整体置 0，直接显示/隐藏）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional

from PySide6.QtCore import QPropertyAnimation, QEasingCurve, Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import states, theme

DRAWER_DURATION_KEY = "duration-3"  # 240ms


@dataclass(frozen=True)
class Anomaly:
    """一处越界/异常标记。"""

    code: str
    message: str
    severity: str  # error | warning


def _parse(value) -> Optional[datetime]:
    """把时间戳文本转成 datetime（解析不了返回 None，不猜）。"""
    if value is None or value == "" or str(value) == "—":
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip().replace("Z", "+00:00")
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def detect_anomalies(row: Dict) -> List[Anomaly]:
    """检测时间倒挂 / 跨月结算 / 缺执行记录三类异常。"""
    found: List[Anomaly] = []
    order = _parse(row.get("order_start"))
    execution = _parse(row.get("execution_time"))
    charge = _parse(row.get("charge_time"))
    if order and execution and execution < order:
        found.append(Anomaly("TIME_INVERSION", "执行时间早于医嘱开立时间", "error"))
    if execution and charge and execution > charge:
        found.append(Anomaly("CHARGE_BEFORE_EXEC", "收费时间早于执行时间", "error"))
    period = str(row.get("settlement_period") or "")
    if charge and period and charge.strftime("%Y-%m") != period:
        found.append(Anomaly("CROSS_MONTH", "费用日期与结算期间跨月", "warning"))
    if not execution:
        found.append(Anomaly("NO_EXECUTION", "缺执行记录（不代表未执行，需人工核）", "warning"))
    return found


class CollapsibleSection(QFrame):
    """一段可折叠证据：标题栏（QToolButton）+ 内容区。"""

    def __init__(self, title: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("iccEvidenceSection")
        self.setProperty("role", "card")
        self._expanded = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.toggle = QToolButton(self)
        self.toggle.setText(title)
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setCheckable(True)
        self.toggle.setChecked(True)
        self.toggle.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.toggle.toggled.connect(self._on_toggled)
        layout.addWidget(self.toggle)

        self.content = QWidget(self)
        self.content.setObjectName("iccEvidenceSectionContent")
        content_layout = QVBoxLayout(self.content)
        content_layout.setContentsMargins(8, 4, 8, 8)
        content_layout.setSpacing(4)
        layout.addWidget(self.content)

    def _on_toggled(self, checked: bool) -> None:
        self._expanded = checked
        self.content.setVisible(checked)

    def set_expanded(self, expanded: bool) -> None:
        self.toggle.setChecked(expanded)
        self._on_toggled(expanded)

    def is_expanded(self) -> bool:
        return self._expanded

    def add_line(self, text: str, role: str = "") -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        if role:
            label.setProperty("role", role)
        self.content.layout().addWidget(label)
        return label


class EvidenceDrawer(QFrame):
    """三段证据抽屉本体。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("iccEvidenceDrawerContent")
        self.setProperty("role", "card")
        self._tokens = theme.load_tokens()
        self._animations_enabled = True
        self._animation: QPropertyAnimation | None = None
        self._anomaly_labels: List[QLabel] = []
        self._last_anomalies: List[Anomaly] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.charge_section = CollapsibleSection("费用行原值", self)
        self.order_section = CollapsibleSection("对应医嘱", self)
        self.execution_section = CollapsibleSection("执行记录", self)
        for section in (self.charge_section, self.order_section, self.execution_section):
            layout.addWidget(section)

        # 三枚时间戳：同列对齐（标签列固定宽），值列逐个填充。
        timeline = QWidget(self)
        timeline.setObjectName("iccEvidenceTimeline")
        grid = QGridLayout(timeline)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(2)
        for row, (key, caption) in enumerate(
            (("order_start", "开立"), ("execution_time", "执行"), ("charge_time", "收费"))
        ):
            cap = QLabel(caption)
            cap.setProperty("role", "caption")
            grid.addWidget(cap, row, 0)
            value = QLabel("—")
            value.setObjectName(f"iccTime_{key}")
            grid.addWidget(value, row, 1)
        layout.addWidget(timeline)

        self.anomaly_box = QWidget(self)
        self.anomaly_box.setObjectName("iccAnomalyBox")
        anomaly_layout = QVBoxLayout(self.anomaly_box)
        anomaly_layout.setContentsMargins(0, 0, 0, 0)
        anomaly_layout.setSpacing(2)
        layout.addWidget(self.anomaly_box)
        layout.addStretch(1)

    # ---------------------------------------------------------------- 动画

    def set_animations_enabled(self, enabled: bool) -> None:
        """「关闭动画」开关：关闭时时长归零（等价 reduced-motion）。"""
        self._animations_enabled = enabled

    def animations_enabled(self) -> bool:
        return self._animations_enabled

    def drawer_duration_ms(self) -> int:
        """动画时长取自令牌 motion.duration-3，关闭时为 0。"""
        return theme.motion_durations(self._tokens, self._animations_enabled)[DRAWER_DURATION_KEY]

    def animate_in(self) -> None:
        """抽屉进场：240ms 展开（关闭动画时直接显示）。"""
        duration = self.drawer_duration_ms()
        self.show()
        if duration == 0:
            self.setMaximumHeight(16777215)
            return
        self._animation = QPropertyAnimation(self, b"maximumHeight", self)
        self._animation.setDuration(duration)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._animation.setStartValue(self.height())
        self._animation.setEndValue(self.sizeHint().height())
        self._animation.start()

    def animate_out(self) -> None:
        """抽屉退场：240ms 收起（关闭动画时直接隐藏）。"""
        duration = self.drawer_duration_ms()
        if duration == 0:
            self.hide()
            return
        self._animation = QPropertyAnimation(self, b"maximumHeight", self)
        self._animation.setDuration(duration)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._animation.setStartValue(self.height())
        self._animation.setEndValue(0)
        self._animation.finished.connect(self.hide)
        self._animation.start()

    # ---------------------------------------------------------------- 内容

    def show_finding(self, row: Dict) -> None:
        """填入一条差异的三段证据与时间戳，并标注越界项。"""
        self._last_anomalies = detect_anomalies(row)
        for section in (self.charge_section, self.order_section, self.execution_section):
            while section.content.layout().count():
                item = section.content.layout().takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

        self.charge_section.add_line(f"费用行号：{row.get('charge_no', '—')}", "numeric")
        self.charge_section.add_line(f"项目：{row.get('item_name', '—')}")
        self.charge_section.add_line(f"金额：{row.get('amount', '—')}")
        if row.get("source_file"):
            self.charge_section.add_line(f"来源：{row['source_file']} 第 {row.get('source_line', '—')} 行", "caption")

        self.order_section.add_line(f"医嘱号：{row.get('order_no') or '缺失'}", "numeric")
        self.order_section.add_line(f"医嘱状态：{row.get('order_status', '—')}")

        self.execution_section.add_line(f"执行记录号：{row.get('execution_no') or '缺失'}", "numeric")

        for key in ("order_start", "execution_time", "charge_time"):
            target = self.findChild(QLabel, f"iccTime_{key}")
            if target is not None:
                target.setText(str(row.get(key) or "—"))

        self._render_anomalies(detect_anomalies(row))

    def _render_anomalies(self, anomalies: List[Anomaly]) -> None:
        while self.anomaly_box.layout().count():
            item = self.anomaly_box.layout().takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._anomaly_labels = []
        for anomaly in anomalies:
            label = QLabel(f"{anomaly.code}：{anomaly.message}")
            label.setProperty("role", anomaly.severity)
            label.setWordWrap(True)
            self.anomaly_box.layout().addWidget(label)
            self._anomaly_labels.append(label)

    def anomaly_codes(self) -> List[str]:
        """当前标注的异常码（供自检）。"""
        return [a.code for a in self._last_anomalies]

    def show_finding_with_codes(self, row: Dict) -> List[str]:
        """填入并返回异常码（便捷入口）。"""
        self.show_finding(row)
        return [a.code for a in self._last_anomalies]
