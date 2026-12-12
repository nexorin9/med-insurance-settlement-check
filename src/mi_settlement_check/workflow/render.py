"""差异说明渲染器：结果 → 人可读文档。

参考 great_expectations 的 _prescriptive_renderer / ResultFormat：结果对象负责
判定，渲染器负责把「哪一行哪一栏违反哪条口径、建议改成什么」写成人话。
只输出行号 / 字段名 / 金额 / 掩码病例键，不输出患者可识别明细。
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from ..engine.results import EvaluationResult

SEVERITY_ORDER = {"blocker": 0, "major": 1, "minor": 2}
SEVERITY_TEXT = {"blocker": "阻断", "major": "重要", "minor": "提示"}


def _row(violation: Any) -> str:
    data = violation.to_dict() if hasattr(violation, "to_dict") else dict(violation)
    current = str(data.get("current_value", "")).replace("|", "\\|")
    suggestion = str(data.get("suggested_value") or data.get("suggestion_direction") or "待人工确认")
    suggestion = suggestion.replace("|", "\\|")
    return (
        f"| {data.get('row_number')} | {data.get('field_path')} | {current} | "
        f"{data.get('rule_id')} | {data.get('basis')} | "
        f"{SEVERITY_TEXT.get(data.get('severity'), data.get('severity'))} | {suggestion} |"
    )


HEADER = (
    "| 行号 | 字段 | 现值 | 命中规则 | 条款出处 | 严重度 | 建议改值方向 |\n"
    "|---|---|---|---|---|---|---|"
)


def render_diff(result: EvaluationResult, view: str = "severity", title: str = "医保结算清单差异说明") -> str:
    """两种视图：severity（阻断优先）与 rule（按规则分组）。"""
    if view not in ("severity", "rule"):
        raise ValueError(f"未知视图 {view!r}")
    summary = result.summary()
    lines = [
        f"# {title}",
        "",
        f"- 批次：{result.batch_ref or '未命名批次'}",
        f"- 规则集版本：{result.ruleset_version or '未指定'}",
        f"- 总行数：{summary['total_rows']} ｜ 命中行数：{summary['hit_row_count']} ｜ 命中条数：{summary['total_violations']}",
        f"- 样本数（每规则封顶 {result.sample_cap}）：{summary['sampled_violations']} ｜ 全量计数：{summary['total_violations']}",
        f"- 跳过：{summary['skipped_count']} ｜ 不可判定：{summary['indeterminate_count']} ｜ 实体歧义：{summary['ambiguous_count']}",
        "",
        "> 本说明仅含行号、字段名、金额与掩码病例键；患者可识别字段不落产物。",
        "",
    ]
    violations = result.sample_violations()
    if view == "severity":
        lines.append("## 按严重度排序（阻断项在前）")
        lines.append("")
        lines.append(HEADER)
        for violation in sorted(
            violations,
            key=lambda v: (SEVERITY_ORDER.get(v.severity, 9), v.row_number, v.rule_id),
        ):
            lines.append(_row(violation))
    else:
        lines.append("## 按规则分组（口径逐条看）")
        grouped: dict[str, list[Any]] = defaultdict(list)
        for violation in violations:
            grouped[violation.rule_id].append(violation)
        for rule_id in sorted(grouped):
            lines.append("")
            lines.append(f"### {rule_id} ｜ {grouped[rule_id][0].basis}")
            lines.append("")
            lines.append(HEADER)
            for violation in sorted(grouped[rule_id], key=lambda v: v.row_number):
                lines.append(_row(violation))
    if not violations:
        lines.extend(["", "本批次无异常命中。未覆盖字段与不可判定项见上方汇总，不计入通过数。"])
    lines.append("")
    return "\n".join(lines)


__all__ = ["render_diff", "SEVERITY_ORDER", "SEVERITY_TEXT"]
