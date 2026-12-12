"""60 例金标准逐例断言：正负样本、来源可追、差异字段可定位。"""

import json
import os
from pathlib import Path

import pytest

from mi_settlement_check.engine.evaluator import EvaluationContext, evaluate_rows
from mi_settlement_check.rules.compiler import compile_ruleset

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GOLD = PROJECT_ROOT / "fixtures" / "gold" / "gold_cases.json"


def _domain_root() -> Path:
    override = os.environ.get("MI_DOMAIN_DIR")
    return Path(override) if override else PROJECT_ROOT.parents[2] / "domain"


def test_gold_inventory() -> None:
    payload = json.loads(GOLD.read_text(encoding="utf-8"))
    cases = payload["cases"]
    assert len(cases) >= 50
    assert sum(1 for c in cases if c["negative"]) >= 20
    assert len({c["id"] for c in cases}) == len(cases)
    for case in cases:
        source = str(case["source_case"]).split("#", 1)[0]
        assert (_domain_root() / source).exists(), f"{case['id']} 来源不存在：{source}"


def test_each_gold_case(ruleset_path: Path) -> None:
    payload = json.loads(GOLD.read_text(encoding="utf-8"))
    ruleset = compile_ruleset(ruleset_path)
    for case in payload["cases"]:
        rule_id = str(case["expect"]["rule_id"])
        status = str(case["expect"]["status"])
        row = dict(case["input"])
        row["_row_number"] = 1
        result = evaluate_rows([row], ruleset, EvaluationContext())
        if status == "out_of_scope":
            assert rule_id == "", f"{case['id']} 范围外案例不得给出规则 id"
            continue
        hit = [v.rule_id for v in result.violations if v.rule_id == rule_id]
        if status == "violation":
            assert rule_id in hit, (
                f"{case['id']} 期望命中 {rule_id}，实际={hit}；"
                f"依据={case['basis']}"
            )
        elif status == "pass":
            assert rule_id not in hit, (
                f"{case['id']} 期望 {rule_id} 不命中，实际={hit}；"
                f"依据={case['basis']}"
            )
        else:
            pytest.fail(f"{case['id']} 未知期望状态 {status}")
