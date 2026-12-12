"""异常样本封顶与全量计数一致性。"""

from mi_settlement_check.engine.results import EvaluationResult
from mi_settlement_check.rules.model import Violation


def _violation(index: int) -> Violation:
    return Violation(
        rule_id="R002", row_number=index, field_path="入院途径",
        current_value="5", basis="测试文号〔2026〕1号", severity="major", message="值域越界",
    )


def test_cap_20_but_full_count_25() -> None:
    result = EvaluationResult(total_rows=25, violations=[_violation(i) for i in range(1, 26)])
    summary = result.summary()
    assert summary["sampled_violations"] == 20
    assert summary["total_violations"] == 25
    assert summary["cap_consistency"] is True
    assert result.assert_cap_consistency() is True


def test_counts_and_skipped_indeterminate() -> None:
    result = EvaluationResult(
        total_rows=3,
        violations=[_violation(1), _violation(2)],
        skipped=[{"row_number": 1, "reason": "条件不成立"}],
        indeterminate=[{"row_number": 2, "status": "indeterminate"}],
    )
    summary = result.summary()
    assert summary["per_rule_counts"] == {"R002": 2}
    assert summary["skipped_count"] == 1
    assert summary["indeterminate_count"] == 1
    assert summary["hit_rate"] == round(2 / 3, 6)
