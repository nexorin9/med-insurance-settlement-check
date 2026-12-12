"""规则集完整性校验与覆盖度报告。

避免「规则写了但字段名写错导致永不命中」的静默失效：basis / severity /
field_path / 值域枚举均在编译期与 CI 期校验，报告落 rulesets/coverage_report.json。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..ingest.aliases import ALIASES, CANONICAL_FIELDS, build_alias_index
from .model import RuleSet

DOMAIN_VALUE_SETS: dict[str, set[str]] = {
    "入院途径": {"1", "2", "3", "9"},
    "治疗类别": {"1", "2", "3"},
    "住院医疗类型": {"1", "2"},
    "离院方式": {"1", "2", "3", "4", "5", "9"},
}
BASIS_RE = re.compile(r"〔\d{4}〕|Q/|规范|细则|清单填写")


@dataclass
class IntegrityReport:
    version: str = ""
    rule_count: int = 0
    covered_fields: list[str] = field(default_factory=list)
    not_covered_fields: list[str] = field(default_factory=list)
    missing_basis: list[str] = field(default_factory=list)
    dead_rules: list[str] = field(default_factory=list)
    value_set_mismatches: list[str] = field(default_factory=list)
    alias_conflicts: list[str] = field(default_factory=list)
    severity_missing: list[str] = field(default_factory=list)
    layer_counts: dict[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not any(
            (
                self.missing_basis,
                self.dead_rules,
                self.value_set_mismatches,
                self.alias_conflicts,
                self.severity_missing,
            )
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "rule_count": self.rule_count,
            "covered_fields": self.covered_fields,
            "not_covered_fields": self.not_covered_fields,
            "missing_basis": self.missing_basis,
            "dead_rules": self.dead_rules,
            "value_set_mismatches": self.value_set_mismatches,
            "alias_conflicts": self.alias_conflicts,
            "severity_missing": self.severity_missing,
            "layer_counts": self.layer_counts,
            "ok": self.ok,
        }


def validate_ruleset(ruleset: RuleSet) -> IntegrityReport:
    report = IntegrityReport(version=ruleset.version, rule_count=len(ruleset.rules))
    known = set(CANONICAL_FIELDS)
    alias_names = {name for names in ALIASES.values() for name in names}
    try:
        build_alias_index()
    except ValueError as exc:
        report.alias_conflicts.append(str(exc))
    for rule in ruleset.rules:
        if not str(rule.basis.document).strip() or not BASIS_RE.search(str(rule.basis.document)):
            report.missing_basis.append(rule.id)
        if not rule.severity:
            report.severity_missing.append(rule.id)
        if rule.field_path not in known and rule.field_path not in alias_names:
            report.dead_rules.append(f"{rule.id}: 字段 {rule.field_path} 未命中别名表")
        if rule.coverage.value == "not_covered":
            report.not_covered_fields.append(rule.field_path)
        else:
            report.covered_fields.append(rule.field_path)
        expected = DOMAIN_VALUE_SETS.get(rule.field_path)
        allowed = rule.params.get("allowed")
        if expected and allowed:
            if {str(v) for v in allowed} != expected:
                report.value_set_mismatches.append(
                    f"{rule.id}: {rule.field_path} 值域 {allowed} 与资产 {sorted(expected)} 不一致"
                )
        layer = rule.layer.value
        report.layer_counts[layer] = report.layer_counts.get(layer, 0) + 1
    for error in ruleset.errors:
        rid = error.get("rule_id") or "<ruleset>"
        if "basis" in error.get("reason", "").lower():
            report.missing_basis.append(rid)
    return report


def write_coverage_report(report: IntegrityReport, path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8"
    )
    return target
