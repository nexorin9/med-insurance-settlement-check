"""重试、降级与模型调用审计元数据（M5）。

超时 / 连接错误 / 5xx / 不可解析响应 → 指数退避重试 ≤2 次 → 降级为规则摘要；
降级结果标记「不可自动采纳」。模型永不自动采纳、永不提交、不推进批次状态。
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

import httpx

from ..rules.model import Rule
from .gateway import ModelGateway
from .schema import AttributionInput, parse_output, validate_output


@dataclass
class AttributionResult:
    output: Any | None
    degraded: bool
    reason: str
    metadata: dict[str, Any]
    auto_adoptable: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "output": self.output.to_dict() if self.output else None,
            "degraded": self.degraded,
            "reason": self.reason,
            "metadata": self.metadata,
            "auto_adoptable": self.auto_adoptable,
        }


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError, httpx.NetworkError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code >= 500
    if isinstance(exc, (ValueError, KeyError, IndexError, TypeError)):
        return True
    return False


def rule_summary(rule: Rule, payload: AttributionInput) -> str:
    suggestion = (
        "；".join(rule.candidate_corrections)
        if rule.candidate_corrections
        else "请按条款原文人工核对后填写"
    )
    return f"规则 {rule.id} 命中：{rule.description or rule.field_path}。建议：{suggestion}"


def attribute_with_fallback(
    payload: AttributionInput,
    gateway: ModelGateway,
    rule: Rule,
    *,
    max_retries: int | None = None,
    backoff_base: float = 0.02,
    audit_sink: Callable[[dict[str, Any]], None] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> AttributionResult:
    attempts = (gateway.config.max_retries if max_retries is None else max_retries) + 1
    last_reason = ""
    last_metadata: dict[str, Any] = {}
    for attempt in range(attempts):
        try:
            response = gateway.attribute(payload)
            last_metadata = response.metadata
            parsed = parse_output(response.raw_text)
            output, errors = validate_output(parsed, rule, payload.candidate_rule_ids or [rule.id])
            if errors:
                last_reason = "结构化校验失败：" + "；".join(errors)
                # schema 失败不重试，直接降级，避免模型重复输出同样非法内容
                break
            metadata = dict(response.metadata)
            metadata["attempts"] = attempt + 1
            if audit_sink:
                audit_sink(metadata)
            return AttributionResult(output, False, "", metadata, auto_adoptable=False)
        except Exception as exc:  # noqa: BLE001 - 降级路径必须吞掉所有模型侧异常
            last_reason = f"{type(exc).__name__}: {exc}"
            last_metadata = {
                "model_call_id": f"model-degraded-{attempt + 1}",
                "model": gateway.config.model,
                "elapsed_ms": 0.0,
                "degraded": True,
                "input_summary": f"{payload.rule_id}:{payload.field_path}",
                "output_summary": last_reason[:200],
                "rule_id": payload.rule_id,
                "row_number": int(payload.row_context.get("row_number", 0)),
            }
            if not _is_retryable(exc) or attempt == attempts - 1:
                break
            sleep_fn(backoff_base * (2 ** attempt))

    metadata = dict(last_metadata)
    metadata.update(
        {
            "degraded": True,
            "attempts": min(attempts, attempt + 1),
            "reason": last_reason,
            "summary": rule_summary(rule, payload),
        }
    )
    if audit_sink:
        audit_sink(metadata)
    return AttributionResult(None, True, last_reason, metadata, auto_adoptable=False)


__all__ = ["AttributionResult", "attribute_with_fallback", "rule_summary"]
