"""界面可测纯函数：数值格式化 / 状态文案 / 按钮启用 / 破坏性确认前置。

不依赖 Qt，无显示环境也可回归；CLI 复用同一状态文案映射。
"""

from __future__ import annotations

from typing import Any

from .tokens import SEVERITY_LABEL

STATUS_TEXT = {
    "待导入": "待导入 · 请拖入清单文件",
    "已导入": "已导入 · 等待校验",
    "已校验": "已校验 · 请逐条确认",
    "待确认": "待确认 · 可生成修正清单",
    "已确认": "已确认 · 可生成修正清单",
    "已生成修正清单": "已生成修正清单 · 等待预检",
    "已预检": "已预检 · 等待提交",
    "已提交": "已提交 · 等待回执",
    "已回执": "已回执 · 批次闭环",
    "被退回": "被退回 · 可编辑后再提交",
}


def format_count(value: int | float) -> str:
    return f"{int(value):,} 行"


def format_hit_rate(hits: int, total: int) -> str:
    if total <= 0:
        return "0.0%"
    return f"{hits / total * 100:.1f}%"


def format_duration(ms: float) -> str:
    if ms < 1000:
        return f"{ms:.0f} ms"
    return f"{ms / 1000:.1f} s"


def status_text(state: str) -> str:
    return STATUS_TEXT.get(state, f"未知状态：{state}")


def severity_label(severity: str) -> str:
    return SEVERITY_LABEL.get(severity, severity)


def can_confirm(item_status: str, batch_state: str) -> bool:
    """未确认行禁用采纳；提交后禁止全部写操作。"""
    if batch_state in ("已提交", "已回执"):
        return False
    return item_status == "pending" and batch_state in ("已校验", "待确认", "已导入")


def can_withdraw(item_status: str, batch_state: str) -> bool:
    if batch_state in ("已提交", "已回执"):
        return False
    return item_status == "accepted"


def needs_destructive_confirm(action: str) -> bool:
    """撤回为破坏性操作，需二次确认后才执行。"""
    return action in ("withdraw", "撤回")


def responsive_layout(width: int) -> str:
    """1280 档三栏；768 档折叠右栏为抽屉。"""
    return "compact" if width < 1000 else "wide"


def metrics_from_summary(summary: dict[str, Any]) -> dict[str, str]:
    return {
        "violations": format_count(summary.get("violation_count", 0)),
        "rules": format_count(summary.get("per_rule_counts", {}).__len__()),
        "hit_rate": format_hit_rate(summary.get("hit_row_count", 0), summary.get("total_rows", 0)),
        "duration": format_duration(summary.get("total_elapsed_ms", 0)),
    }


__all__ = [
    "STATUS_TEXT", "can_confirm", "can_withdraw", "format_count", "format_duration",
    "format_hit_rate", "metrics_from_summary", "needs_destructive_confirm",
    "responsive_layout", "severity_label", "status_text",
]
