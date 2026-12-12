"""规则集编译：合法、缺 basis、非法 severity / type、重复 rule_id。"""

from pathlib import Path

import pytest

from mi_settlement_check.rules.compiler import CompileError, compile_ruleset


def _write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "ruleset.yaml"
    path.write_text(body, encoding="utf-8")
    schema = Path(__file__).resolve().parents[1] / "rulesets" / "settlement_schema.json"
    (tmp_path / "settlement_schema.json").write_text(schema.read_text(encoding="utf-8"), encoding="utf-8")
    return path


def test_valid_ruleset_compiles(ruleset_path: Path) -> None:
    ruleset = compile_ruleset(ruleset_path)
    assert len(ruleset.rules) >= 8
    assert ruleset.errors == []
    assert all(rule.basis.document and rule.severity.value for rule in ruleset.rules)


def test_missing_basis_reports_rule_id(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        'version: "test"\nrules:\n  - id: R001\n    type: existence\n'
        '    field_path: 清单流水号\n    severity: blocker\n',
    )
    with pytest.raises(CompileError) as exc:
        compile_ruleset(path)
    assert any("R001" in e["rule_id"] for e in exc.value.errors)


def test_unknown_severity_and_type(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        'version: "test"\nrules:\n  - id: R002\n    type: magic\n'
        '    field_path: 清单流水号\n    basis: "测试文号〔2026〕1号"\n    severity: urgent\n',
    )
    with pytest.raises(CompileError) as exc:
        compile_ruleset(path)
    reasons = " ".join(e["reason"] for e in exc.value.errors)
    assert "type" in reasons and "severity" in reasons


def test_duplicate_rule_id(tmp_path: Path) -> None:
    body = (
        'version: "test"\nrules:\n'
        '  - id: R003\n    type: existence\n    field_path: 清单流水号\n'
        '    basis: "测试文号〔2026〕1号"\n    severity: blocker\n'
        '  - id: R003\n    type: existence\n    field_path: 结算期间\n'
        '    basis: "测试文号〔2026〕1号"\n    severity: blocker\n'
    )
    with pytest.raises(CompileError) as exc:
        compile_ruleset(_write(tmp_path, body))
    assert any("重复" in e["reason"] for e in exc.value.errors)
