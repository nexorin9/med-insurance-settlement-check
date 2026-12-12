"""规则数据模型：Rule / RuleSet / Severity / Basis / RuleType。

规则是数据，不是代码。每条规则必须携带 basis（文号来源）与 severity，
编译期缺任一项即报错并指名 rule_id（不静默跳过）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    """严重度：blocker 阻断提交；major 必须复核；minor 提示。"""

    BLOCKER = "blocker"
    MAJOR = "major"
    MINOR = "minor"


class RuleType(str, Enum):
    """七类判定算子。"""

    EXISTENCE = "existence"
    VALUE_SET = "value_set"
    STRUCTURE = "structure"
    UNIQUE = "unique"
    TIME_ORDER = "time_order"
    LINKAGE = "linkage"
    RECONCILIATION = "reconciliation"


class Layer(str, Enum):
    """规则资产分层。"""

    ASSET_VERIFIED = "asset_verified"
    OFFICIAL_STYLE = "official_style"


class Coverage(str, Enum):
    """覆盖状态：not_covered 不计入通过；dictionary_required 需字典装载。"""

    COVERED = "covered"
    NOT_COVERED = "not_covered"
    DICTIONARY_REQUIRED = "dictionary_required"


@dataclass(frozen=True)
class Basis:
    """条款出处；document 必填，article 与 source_path 用于溯源。"""

    document: str
    article: str = ""
    source_path: str = ""

    def __str__(self) -> str:
        return self.document + (f"·{self.article}" if self.article else "")

    def to_dict(self) -> dict[str, str]:
        return {
            "document": self.document,
            "article": self.article,
            "source_path": self.source_path,
        }


@dataclass
class Rule:
    """一条可执行规则。"""

    id: str
    type: RuleType
    field_path: str
    basis: Basis
    severity: Severity
    params: dict[str, Any] = field(default_factory=dict)
    condition: dict[str, Any] | None = None
    layer: Layer = Layer.ASSET_VERIFIED
    coverage: Coverage = Coverage.COVERED
    description: str = ""
    candidate_corrections: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type.value,
            "field_path": self.field_path,
            "basis": str(self.basis),
            "severity": self.severity.value,
            "layer": self.layer.value,
            "coverage": self.coverage.value,
            "description": self.description,
            "params": self.params,
            "candidate_corrections": self.candidate_corrections,
        }


@dataclass
class RuleSet:
    """规则套：版本 + 生效统筹区 + 规则清单 + 编译错误。"""

    version: str
    rules: list[Rule]
    region: str = "*"
    effective_period: str = ""
    source_path: str = ""
    errors: list[dict[str, str]] = field(default_factory=list)

    def get(self, rule_id: str) -> Rule | None:
        for rule in self.rules:
            if rule.id == rule_id:
                return rule
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "region": self.region,
            "effective_period": self.effective_period,
            "rules": [r.to_dict() for r in self.rules],
            "errors": list(self.errors),
        }


@dataclass
class Violation:
    """逐行命中明细。current_value 只写脱敏后的可公开值。"""

    rule_id: str
    row_number: int
    field_path: str
    current_value: str
    basis: str
    severity: str
    message: str
    suggestion_direction: str = ""
    suggested_value: str = ""
    masked_case_key: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = {
            "rule_id": self.rule_id,
            "row_number": self.row_number,
            "field_path": self.field_path,
            "current_value": self.current_value,
            "basis": self.basis,
            "severity": self.severity,
            "message": self.message,
            "suggestion_direction": self.suggestion_direction,
            "suggested_value": self.suggested_value,
            "masked_case_key": self.masked_case_key,
        }
        data.update(self.extra)
        return data
