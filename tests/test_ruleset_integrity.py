"""规则集完整性与覆盖度报告。"""

from pathlib import Path

from mi_settlement_check.ingest.aliases import AliasConflictError, normalize_headers
from mi_settlement_check.rules.model import Basis, Rule, RuleSet, RuleType, Severity
from mi_settlement_check.rules.validate import validate_ruleset, write_coverage_report


def _ruleset(rule: Rule) -> RuleSet:
    return RuleSet("test", [rule])


def _rule(field: str = "入院途径", basis: str = "测试文号〔2026〕1号", severity: Severity = Severity.MAJOR, **params: object) -> Rule:
    return Rule(
        "R001", RuleType.VALUE_SET, field, Basis(basis), severity, params=params
    )


def test_good_ruleset() -> None:
    report = validate_ruleset(_ruleset(_rule(allowed=[1, 2, 3, 9])))
    assert report.ok and report.rule_count == 1


def test_bad_field_basis_severity() -> None:
    bad_field = validate_ruleset(_ruleset(_rule(field="不存在的列", allowed=[1])))
    assert bad_field.dead_rules
    bad_basis = validate_ruleset(_ruleset(_rule(basis="无文号")))
    assert bad_basis.missing_basis
    bad_value = validate_ruleset(_ruleset(_rule(allowed=[1, 2])))
    assert bad_value.value_set_mismatches


def test_alias_conflict_is_explicit() -> None:
    try:
        normalize_headers(["清单流水号", "流水号"])
    except AliasConflictError as exc:
        assert "清单流水号" in str(exc)
    else:
        raise AssertionError("同一标准列被两个原始列名命中必须报错")


def test_coverage_report_file(tmp_path: Path) -> None:
    report = validate_ruleset(_ruleset(_rule(allowed=[1, 2, 3, 9])))
    path = write_coverage_report(report, tmp_path / "coverage_report.json")
    data = path.read_text(encoding="utf-8")
    for key in ("rule_count", "covered_fields", "missing_basis", "dead_rules"):
        assert key in data
