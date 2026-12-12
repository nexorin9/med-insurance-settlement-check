"""归因结构化输入输出与再校验（M5）。

模型只能从候选条款 id 里选，suggested_value 必须能通过该规则的类型/值域复校；
任一不满足即判结构化校验失败并走 fallback，模型输出永不自动采纳。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..rules import operators
from ..rules.model import Rule

VERDICTS = {"attributed", "no_change", "needs_human"}


@dataclass
class AttributionInput:
    rule_id: str
    basis: str
    field_path: str
    current_value: str
    candidate_corrections: list[str] = field(default_factory=list)
    row_context: dict[str, Any] = field(default_factory=dict)
    candidate_rule_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "basis": self.basis,
            "field_path": self.field_path,
            "current_value": self.current_value,
            "candidate_corrections": list(self.candidate_corrections),
            "row_context": dict(self.row_context),
            "candidate_rule_ids": list(self.candidate_rule_ids),
        }


@dataclass
class AttributionOutput:
    verdict: str
    error_cause_code: str
    suggested_value: str
    citation_rule_ids: list[str]
    rationale: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "error_cause_code": self.error_cause_code,
            "suggested_value": self.suggested_value,
            "citation_rule_ids": list(self.citation_rule_ids),
            "rationale": self.rationale,
        }


def parse_output(raw: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError(f"模型输出不可解析为 JSON：{exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("模型输出必须是 JSON 对象")
    return data


def validate_output(
    payload: dict[str, Any],
    rule: Rule,
    candidate_rule_ids: list[str] | None = None,
) -> tuple[AttributionOutput | None, list[str]]:
    """结构化再校验；返回 (输出, 错误列表)。"""
    errors: list[str] = []
    candidates = set(candidate_rule_ids or [rule.id])
    verdict = str(payload.get("verdict") or "")
    if verdict not in VERDICTS:
        errors.append(f"verdict 取值非法：{verdict!r}")
    rationale = str(payload.get("rationale") or "").strip()
    if not rationale:
        errors.append("rationale 不得为空")
    citations = payload.get("citation_rule_ids") or []
    if not isinstance(citations, list) or any(c not in candidates for c in citations):
        errors.append(f"citation_rule_ids 必须是候选条款 {sorted(candidates)} 的子集")
    suggested = str(payload.get("suggested_value") or "")
    if suggested:
        context = dict(payload.get("row_context") or {})
        context["_row_number"] = int(context.get("row_number", 0))
        probe = dict(context)
        probe[rule.field_path] = suggested
        violations = operators.evaluate(rule, probe)
        if violations:
            errors.append(f"suggested_value {suggested!r} 未通过规则复校：{violations[0].message}")
    if errors:
        return None, errors
    return (
        AttributionOutput(
            verdict=verdict,
            error_cause_code=str(payload.get("error_cause_code") or ""),
            suggested_value=suggested,
            citation_rule_ids=list(citations),
            rationale=rationale,
        ),
        [],
    )


def build_prompt(payload: AttributionInput) -> str:
    return (
        "你是医保结算清单归因助手。只根据给定条款与候选改值，输出 JSON："
        "{\"verdict\",\"error_cause_code\",\"suggested_value\",\"citation_rule_ids\",\"rationale\"}。\n"
        + json.dumps(payload.to_dict(), ensure_ascii=False)
    )
