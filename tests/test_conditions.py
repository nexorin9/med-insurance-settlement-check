"""行条件 And / Comparison / Nullity 与不可判定态。"""

from mi_settlement_check.engine.conditions import evaluate_condition
from mi_settlement_check.engine.evaluator import EvaluationContext, evaluate_rows
from mi_settlement_check.rules.model import (
    Basis, Coverage, Rule, RuleSet, RuleType, Severity,
)

ROW = {"_row_number": 1, "离院方式": 2, "主要手术操作名称": "手术", "入院途径": "x"}


def test_comparison_and_nullity() -> None:
    assert evaluate_condition({"kind": "comparison", "field": "离院方式", "op": "eq", "value": 2}, ROW).matched
    assert not evaluate_condition({"kind": "comparison", "field": "离院方式", "op": "eq", "value": 3}, ROW).matched
    assert evaluate_condition({"kind": "nullity", "field": "主要手术操作名称", "op": "not_null"}, ROW).matched
    assert not evaluate_condition({"kind": "nullity", "field": "未填字段", "op": "not_null"}, ROW).matched


def test_and_and_type_mismatch() -> None:
    condition = {
        "kind": "and",
        "children": [
            {"kind": "comparison", "field": "离院方式", "op": "eq", "value": 2},
            {"kind": "nullity", "field": "主要手术操作名称", "op": "not_null"},
        ],
    }
    assert evaluate_condition(condition, ROW).matched
    bad = {"kind": "comparison", "field": "入院途径", "op": "gt", "value": 1}
    outcome = evaluate_condition(bad, ROW)
    assert not outcome.matched and "类型不符" in outcome.reason


def test_skipped_and_indeterminate_counts() -> None:
    conditional = Rule(
        id="R1", type=RuleType.EXISTENCE, field_path="拟接收机构名称",
        basis=Basis("测试文号〔2026〕1号"), severity=Severity.MAJOR,
        params={"fields": ["拟接收机构名称"]},
        condition={"kind": "comparison", "field": "离院方式", "op": "eq", "value": 1},
    )
    dictionary_rule = Rule(
        id="R2", type=RuleType.STRUCTURE, field_path="主要诊断代码",
        basis=Basis("测试文号〔2026〕1号"), severity=Severity.MAJOR,
        params={"pattern": r"^[A-Z][0-9]{5}$", "dictionary": "测试字典"},
        coverage=Coverage.DICTIONARY_REQUIRED,
    )
    ruleset = RuleSet("test", [conditional, dictionary_rule])
    rows = [{"_row_number": 1, "离院方式": 2, "主要诊断代码": "J18801"}]
    result = evaluate_rows(rows, ruleset, EvaluationContext(dictionaries_loaded=False))
    assert result.skipped_count == 1
    assert result.indeterminate_count == 1
    assert result.summary()["violation_count"] == 0

    loaded = evaluate_rows(
        rows, ruleset,
        EvaluationContext(dictionaries_loaded=True, loaded_dictionaries={"测试字典"}),
    )
    assert loaded.indeterminate_count == 0
