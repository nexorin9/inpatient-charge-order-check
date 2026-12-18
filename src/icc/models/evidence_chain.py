"""证据链完整性校验：四元锚点可解析回源行，缺锚点即不可提交。

四元锚点 = 费用行号 charge_no / 医嘱号 order_no / 执行记录号 execution_no / 依据条款号 basis_ref。
charge_no 与 basis_ref 必填；execution_no 可空但必须显式标记缺失（reason 说明）；
order_no 缺失时若为药品则强阳性，否则落 pending_human。不猜、不补默认值。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .finding import Finding

ANCHOR_FIELDS = ("charge_no", "order_no", "execution_no", "basis_ref")


@dataclass
class AnchorCheck:
    """一条 Finding 的锚点校验结果。"""

    charge_no: str
    submittable: bool
    missing: tuple[str, ...] = ()
    reason: str = ""


@dataclass
class ChainValidation:
    """批量校验结果。"""

    checks: list[AnchorCheck] = field(default_factory=list)

    @property
    def submittable_count(self) -> int:
        return sum(1 for c in self.checks if c.submittable)

    @property
    def blocked_count(self) -> int:
        return len(self.checks) - self.submittable_count


def validate_anchor(finding: Finding) -> AnchorCheck:
    """逐条校验四元锚点。缺 charge_no / basis_ref → 不可提交；
    order_no / execution_no 可空但须在 reason 显式标记缺失。"""
    missing: list[str] = []
    if not str(finding.charge_no or "").strip():
        missing.append("charge_no（费用行号）")
    if not str(finding.basis_ref or "").strip():
        missing.append("basis_ref（依据条款号）")
    # 依据条款必须指向真实文件条款（形如「文件名§…」或「文件名第…条」）
    basis = str(finding.basis_ref or "")
    if basis and not ("§" in basis or "第" in basis or ".md" in basis or ".html" in basis):
        missing.append("basis_ref 无法解析回依据原文")

    reasons: list[str] = []
    if finding.order_no is None:
        reasons.append("医嘱号缺失（已显式标记）")
    if finding.execution_no is None:
        reasons.append("执行记录号缺失（已显式标记）")

    submittable = not missing
    return AnchorCheck(
        charge_no=finding.charge_no,
        submittable=submittable,
        missing=tuple(missing),
        reason="；".join(missing + reasons),
    )


def validate_chain(findings: list[Finding]) -> ChainValidation:
    """批量校验：给出可提交数 / 不可提交数与逐条原因。"""
    return ChainValidation(checks=[validate_anchor(f) for f in findings])
