"""结果聚合、异常样本封顶（全量计数）与可测指标。

参考参考实现 MAX_DISTINCT_VALUES=20：每规则最多保留 20 行样本，
但 total_violations 统计全量命中；封顶只影响给人看的部分，不影响统计口径。
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from ..rules.model import Violation

SAMPLE_CAP = 20


@dataclass
class EvaluationResult:
    batch_ref: str = ""
    ruleset_version: str = ""
    total_rows: int = 0
    violations: list[Violation] = field(default_factory=list)
    skipped: list[dict[str, Any]] = field(default_factory=list)
    indeterminate: list[dict[str, Any]] = field(default_factory=list)
    ambiguous: list[dict[str, Any]] = field(default_factory=list)
    coerce_issues: list[dict[str, Any]] = field(default_factory=list)
    row_latencies_ms: list[float] = field(default_factory=list)
    total_elapsed_ms: float = 0.0
    sample_cap: int = SAMPLE_CAP

    @property
    def total_violations(self) -> int:
        return len(self.violations)

    @property
    def per_rule_counts(self) -> dict[str, int]:
        return dict(Counter(v.rule_id for v in self.violations))

    @property
    def hit_row_count(self) -> int:
        return len({v.row_number for v in self.violations})

    @property
    def sampled_violations(self) -> int:
        return len(self.sample_violations())

    @property
    def skipped_count(self) -> int:
        return len(self.skipped)

    @property
    def indeterminate_count(self) -> int:
        return len(self.indeterminate)

    def sample_violations(self, cap: int | None = None) -> list[Violation]:
        limit = self.sample_cap if cap is None else cap
        seen: Counter[str] = Counter()
        out: list[Violation] = []
        for violation in self.violations:
            if seen[violation.rule_id] >= limit:
                continue
            seen[violation.rule_id] += 1
            out.append(violation)
        return out

    def assert_cap_consistency(self) -> bool:
        """封顶后样本数不超过全量数；计数口径来自未截断列表。"""
        if self.sample_cap < 0:
            raise ValueError("sample_cap 不能为负")
        if self.sampled_violations > self.total_violations:
            raise AssertionError("样本数大于全量命中数，封顶逻辑错误")
        return True

    def summary(self) -> dict[str, Any]:
        consistent = self.assert_cap_consistency()
        return {
            "batch_ref": self.batch_ref,
            "ruleset_version": self.ruleset_version,
            "total_rows": self.total_rows,
            "violation_count": self.total_violations,
            "hit_row_count": self.hit_row_count,
            "hit_rate": round(self.hit_row_count / self.total_rows, 6) if self.total_rows else 0.0,
            "total_violations": self.total_violations,
            "sampled_violations": self.sampled_violations,
            "per_rule_counts": self.per_rule_counts,
            "skipped_count": self.skipped_count,
            "indeterminate_count": self.indeterminate_count,
            "ambiguous_count": len(self.ambiguous),
            "total_elapsed_ms": self.total_elapsed_ms,
            "p95_latency_ms": (
                sorted(self.row_latencies_ms)[max(0, int(len(self.row_latencies_ms) * 0.95) - 1)]
                if self.row_latencies_ms else 0.0
            ),
            "cap_consistency": consistent,
        }

    def to_dict(self) -> dict[str, Any]:
        data = self.summary()
        data.update(
            {
                "samples": [v.to_dict() for v in self.sample_violations()],
                "skipped": self.skipped,
                "indeterminate": self.indeterminate,
                "ambiguous": self.ambiguous,
                "coerce_issues": self.coerce_issues,
                "row_latencies_ms": self.row_latencies_ms,
                "total_elapsed_ms": self.total_elapsed_ms,
            }
        )
        return data


def aggregate(violations: list[Violation], total_rows: int, **kwargs: Any) -> EvaluationResult:
    """从 violation 列表构造聚合结果，供 CLI / 渲染 / 台账共用。"""
    return EvaluationResult(total_rows=total_rows, violations=list(violations), **kwargs)
