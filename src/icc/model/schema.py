"""结构化输出 schema（Pydantic v2）：verdict_label / severity / evidence_refs / reason / confidence。

标签集取值封闭（7 类 + unclassified）；evidence_refs 至少 1 条；越界标签校验失败。
不含姓名 / 身份证 / 住院号明文——schema 层面杜绝患者可识别明细进入模型产物。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..models.enums import SEMANTIC_LABEL_VALUES, SemanticLabel, Severity

MIN_EVIDENCE_REFS = 1

#: 模型可能直接吐中文展示名。先归一化到封闭枚举值，再做越界校验——
#: 别名只映射到标签集内部的合法值，不扩大标签集。
LABEL_ALIASES: dict[str, str] = {label.name: label.value for label in SemanticLabel}


class ModelVerdict(BaseModel):
    """模型结构化结论。"""

    model_config = ConfigDict(extra="forbid")

    verdict_label: str = Field(description="7 类固定标签 + unclassified")
    severity: str = Field(description="error | warning")
    evidence_refs: list[str] = Field(description="依据条目 + 源行号，≥1 条")
    reason: str = Field(default="", description="可读判定理由")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)

    @field_validator("verdict_label", mode="before")
    @classmethod
    def _normalize_label(cls, value: str) -> str:
        """中文展示名 → 规范枚举值；未知值原样透传给越界校验拒绝。"""
        if isinstance(value, str):
            return LABEL_ALIASES.get(value, value)
        return value

    @field_validator("verdict_label")
    @classmethod
    def _check_label(cls, value: str) -> str:
        if value not in SEMANTIC_LABEL_VALUES:
            raise ValueError(f"越界标签：{value}（合法：{sorted(SEMANTIC_LABEL_VALUES)}）")
        return value

    @field_validator("severity")
    @classmethod
    def _check_severity(cls, value: str) -> str:
        if value not in ("error", "warning"):
            raise ValueError(f"越界严重度：{value}")
        return value

    @field_validator("evidence_refs")
    @classmethod
    def _check_refs(cls, value: list[str]) -> list[str]:
        if len(value) < MIN_EVIDENCE_REFS:
            raise ValueError(f"证据引用至少 {MIN_EVIDENCE_REFS} 条")
        return value


def verdict_schema() -> dict[str, Any]:
    """OpenAI-compatible response_format 用的 JSON schema。"""
    return {
        "type": "object",
        "properties": {
            "verdict_label": {"type": "string", "enum": sorted(SEMANTIC_LABEL_VALUES)},
            "severity": {"type": "string", "enum": ["error", "warning"]},
            "evidence_refs": {"type": "array", "items": {"type": "string"}, "minItems": MIN_EVIDENCE_REFS},
            "reason": {"type": "string"},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        },
        "required": ["verdict_label", "severity", "evidence_refs"],
        "additionalProperties": False,
    }
