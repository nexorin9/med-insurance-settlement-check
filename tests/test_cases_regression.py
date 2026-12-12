"""8 条脱敏案例逐条比对期望结论，全命中才算通过。"""

import json
from pathlib import Path

import pytest

from mi_settlement_check.pipeline import run_validation
from mi_settlement_check.rules.compiler import compile_ruleset

CASES_DIR = Path(__file__).resolve().parent / "fixtures" / "cases"


def _actual(run: object, expect: dict[str, object], case_name: str) -> str:
    result = run.result  # type: ignore[attr-defined]
    rule_id = str(expect["rule_id"])
    status = str(expect["status"])
    hit = [v for v in result.violations if v.rule_id == rule_id]
    if status == "violation":
        return "violation" if hit else "no_violation"
    if status == "pass":
        return "violation" if hit else "pass"
    if status == "ambiguous":
        hit = [a for a in result.ambiguous if (("清单流水号" in a.get("reason", "")) if rule_id == "R009" else (rule_id in a.get("reason", "")))]
        return "ambiguous" if hit else "not_ambiguous"
    if status == "coerce_error":
        hit = [i for i in result.coerce_issues if i["field_path"] == "入院途径"]
        return "coerce_error" if hit else "no_coerce_error"
    raise AssertionError(f"未知期望状态：{status}")


def _check(case: dict[str, object], ruleset_path: Path, tmp_path: Path) -> str:
    name = str(case["file"])
    expect = case["expect"]  # type: ignore[index]
    run = run_validation(CASES_DIR / name, ruleset_path, tmp_path / name.replace(".csv", ""))
    actual = _actual(run, expect, name)  # type: ignore[arg-type]
    if actual != expect["status"]:  # type: ignore[index]
        raise AssertionError(f"案例 {name} 期望={expect} 实际={actual}")
    return actual


def test_all_eight_cases_hit(ruleset_path: Path, tmp_path: Path) -> None:
    data = json.loads((CASES_DIR / "expected.json").read_text(encoding="utf-8"))
    assert compile_ruleset(ruleset_path).version == data["ruleset_version"]
    assert len(data["cases"]) == 8
    for case in data["cases"]:
        assert _check(case, ruleset_path, tmp_path)


def test_broken_rule_is_reported_with_diff(ruleset_path: Path, tmp_path: Path) -> None:
    broken = ruleset_path.read_text(encoding="utf-8").replace(
        "allowed: [1, 2, 3, 9]", "allowed: [1]", 1
    )
    path = tmp_path / "broken.yaml"
    path.write_text(broken, encoding="utf-8")
    case = {"file": "value_set_out_of_range.csv", "expect": {"rule_id": "R002", "status": "pass"}}
    with pytest.raises(AssertionError) as exc:
        _check(case, path, tmp_path)
    assert "期望" in str(exc.value) and "实际" in str(exc.value)
