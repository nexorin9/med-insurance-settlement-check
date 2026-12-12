"""九类脏数据：跳过有因、类型错误有原值、别名未命中判不可判定。"""

from pathlib import Path

from mi_settlement_check.engine.evaluator import EvaluationContext, evaluate_rows
from mi_settlement_check.ingest.aliases import normalize_headers
from mi_settlement_check.ingest.coerce import coerce_records
from mi_settlement_check.ingest.readers import read_table
from mi_settlement_check.pipeline import run_validation
from mi_settlement_check.rules.compiler import compile_ruleset
from mi_settlement_check.rules.model import Basis, Rule, RuleType, Severity


def test_blank_trailing_comma_and_extra_delimiter(tmp_path: Path) -> None:
    path = tmp_path / "dirty.csv"
    path.write_text(
        "清单流水号,入院途径\nS1,2\n\n,1\nS2,2,\nS3,2,extra,col\n",
        encoding="utf-8",
    )
    table = read_table(path)
    reasons = [(s["row_number"], s["reason"]) for s in table.skipped]
    assert any("全空行" in reason for _, reason in reasons)
    assert any("行尾逗号" in reason for _, reason in reasons)
    assert any("多余分隔符" in reason for _, reason in reasons)
    assert len(table.rows) == 2


def test_gbk_header_and_overlong_field(tmp_path: Path) -> None:
    path = tmp_path / "mixed.csv"
    path.write_bytes("清单流水号,其他诊断\nS1,".encode("gbk") + ("长" * 1200).encode("gbk") + b"\n")
    mapping = normalize_headers(read_table(path).headers)
    table = read_table(path, mapping)
    assert table.encoding == "gbk" and len(table.rows[0]["其他诊断"]) > 1000


def test_negative_and_empty_amount() -> None:
    rows, issues = coerce_records(
        [{"_row_number": "2", "金额合计": "-1.00", "床位费": ""}]
    )
    assert str(rows[0]["金额合计"]) == "-1.00"
    assert rows[0]["床位费"] is None and issues == []


def test_missing_column_is_indeterminate(ruleset_path: Path) -> None:
    ruleset = compile_ruleset(ruleset_path)
    row = {
        "_row_number": 1, "清单流水号": "S1", "主要诊断名称": "肺炎",
        "主要诊断代码": "J18801", "入院途径": 9, "金额合计": "100.00",
    }
    result = evaluate_rows([row], ruleset, EvaluationContext())
    assert result.indeterminate_count > 0
    assert any(i["rule_id"] == "R011" for i in result.indeterminate)


def test_duplicate_id_and_type_error_are_quarantined(tmp_path: Path, ruleset_path: Path) -> None:
    path = tmp_path / "duplicates.csv"
    path.write_text(
        "清单流水号,结算期间,病例唯一键,入院途径\nDUP,2026-10,M1,甲\nDUP,2026-10,M2,2\n",
        encoding="utf-8",
    )
    run = run_validation(path, ruleset_path, tmp_path / "out")
    assert len(run.result.ambiguous) == 2
    assert any(i["field_path"] == "入院途径" and i["raw_value"] == "甲" for i in run.result.coerce_issues)


def test_unmatched_column_is_reported() -> None:
    mapping = normalize_headers(["清单流水号", "完全未知列"])
    assert "完全未知列" in mapping.unmatched
    rule = Rule("R999", RuleType.EXISTENCE, "完全未知列", Basis("测试文号〔2026〕1号"), Severity.MAJOR)
    assert rule.field_path not in mapping.canonical_to_raw
