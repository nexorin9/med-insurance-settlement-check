"""批次状态机（9 态 + 退回分支）与非法迁移留痕。

参考 great_expectations/core/batch_manager.py 的 active_batch_data_id 安全阀：
批次歧义时返回 None，不猜。状态只能经本状态机合法迁移写入。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

IMPORTED = "已导入"
PENDING = "待确认"
CONFIRMED = "已确认"
EDITABLE = IMPORTED

PRIMARY_STATES = (
    "待导入", "已导入", "已校验", "待确认", "已确认",
    "已生成修正清单", "已预检", "已提交", "已回执",
)
RETURNED = "被退回"

TRANSITIONS: dict[str, set[str]] = {
    "待导入": {"已导入"},
    "已导入": {"已校验"},
    "已校验": {"待确认"},
    "待确认": {"已确认"},
    "已确认": {"已生成修正清单"},
    "已生成修正清单": {"已预检"},
    "已预检": {"已提交"},
    "已提交": {"已回执", RETURNED},
    "已回执": {RETURNED},
    RETURNED: {"已导入"},
}


class IllegalTransitionError(ValueError):
    """非法状态迁移；审计事件已留痕。"""


@dataclass
class BatchStateMachine:
    audit_sink: Callable[[dict[str, Any]], None] | None = None
    current: dict[str, str] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)

    def state_of(self, batch_ref: str) -> str | None:
        return self.current.get(batch_ref, "待导入")

    def transition(
        self,
        batch_ref: str,
        target: str,
        operator: str = "system",
        ruleset_version: str = "",
        detail: str = "",
    ) -> str:
        source = self.state_of(batch_ref) or "待导入"
        if target not in TRANSITIONS.get(source, set()):
            event = {
                "batch_ref": batch_ref,
                "event": "illegal_transition",
                "from": source,
                "to": target,
                "operator": operator,
                "ruleset_version": ruleset_version,
                "detail": detail,
            }
            self.events.append(event)
            if self.audit_sink:
                self.audit_sink(event)
            raise IllegalTransitionError(f"批次 {batch_ref} 不允许从 {source} 迁移到 {target}（已留痕）")
        self.current[batch_ref] = target
        event = {
            "batch_ref": batch_ref,
            "event": "transition",
            "from": source,
            "to": target,
            "operator": operator,
            "ruleset_version": ruleset_version,
            "detail": detail,
        }
        self.events.append(event)
        if self.audit_sink:
            self.audit_sink(event)
        return target

    def advance(self, batch_ref: str, operator: str = "system", ruleset_version: str = "") -> str:
        source = self.state_of(batch_ref) or "待导入"
        targets = TRANSITIONS.get(source, set())
        primary = [target for target in targets if target in PRIMARY_STATES]
        if len(primary) == 1:
            return self.transition(batch_ref, primary[0], operator, ruleset_version)
        if len(targets) == 1:
            return self.transition(batch_ref, next(iter(targets)), operator, ruleset_version)
        raise IllegalTransitionError(f"批次 {batch_ref} 状态 {source} 存在分支，必须显式指定目标")

    def return_for_edit(self, batch_ref: str, reason: str, operator: str = "platform") -> str:
        """被退回 → 可编辑态，可再次提交。"""
        self.transition(batch_ref, RETURNED, operator, detail=reason)
        return self.transition(batch_ref, EDITABLE, operator, detail=f"退回后可编辑：{reason}")


def resolve_state(candidates: list[str] | tuple[str, ...]) -> str | None:
    """批次状态歧义安全阀：0 个或多个候选返回 None。"""
    unique = set(candidates)
    return next(iter(unique)) if len(unique) == 1 else None


__all__ = [
    "PRIMARY_STATES", "RETURNED", "TRANSITIONS", "BatchStateMachine",
    "IllegalTransitionError", "resolve_state",
]
