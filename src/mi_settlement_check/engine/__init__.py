"""校验执行引擎（M4）。"""

from .baseline import compare, naive_baseline
from .batch import Batch, build_batch, file_sha256, freshness_diagnostics, resolve_active_batch
from .conditions import evaluate_condition
from .evaluator import EvaluationContext, evaluate_rows
from .results import EvaluationResult, aggregate

__all__ = [
    "Batch", "build_batch", "file_sha256", "freshness_diagnostics", "resolve_active_batch",
    "evaluate_condition", "EvaluationContext", "evaluate_rows", "EvaluationResult", "aggregate",
    "compare", "naive_baseline",
]
