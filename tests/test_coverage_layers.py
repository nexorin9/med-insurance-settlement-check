"""规则资产分层：本版未覆盖与字典未装载。"""

from mi_settlement_check.engine.evaluator import EvaluationContext, evaluate_rows
from mi_settlement_check.rules.compiler import compile_ruleset
from mi_settlement_check.rules.model import RuleSet


def test_not_covered_does_not_count_as_pass(ruleset_path: str) -> None:
    ruleset = compile_ruleset(ruleset_path)
    row = {"_row_number": 1, "清单流水号": "S1", "主要诊断名称": "肺炎", "主要诊断代码": "J18801"}
    result = evaluate_rows([row], ruleset, EvaluationContext())
    not_covered = [i for i in result.indeterminate if i["status"] == "not_covered"]
    assert not_covered
    assert result.summary()["violation_count"] == 0
    assert result.summary()["indeterminate_count"] >= 1


def test_dictionary_switch_changes_verdict(ruleset_path: str) -> None:
    ruleset = compile_ruleset(ruleset_path)
    row = {"_row_number": 1, "清单流水号": "S1", "主要诊断名称": "肺炎", "主要诊断代码": "J18801"}
    unloaded = evaluate_rows([row], ruleset, EvaluationContext(dictionaries_loaded=False))
    loaded = evaluate_rows(
        [row], ruleset,
        EvaluationContext(dictionaries_loaded=True, loaded_dictionaries={"医保ICD-10诊断代码库"}),
    )
    assert any(i["rule_id"] == "R013" for i in unloaded.indeterminate)
    assert not any(i["rule_id"] == "R013" for i in loaded.indeterminate)
    assert isinstance(ruleset, RuleSet)
