"""人工确认回写：采纳 / 驳回 / 撤回（M6）。

只改本行的确认状态与建议值；撤回回滚原值并写审计事件（旧值 → 新值 → 回滚值）；
未确认行不进上传包。确认动作不推进批次状态。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Confirmation:
    key: str
    row_number: int
    field_path: str
    current_value: str
    suggested_value: str
    status: str = "pending"
    new_value: str = ""
    operator: str = ""
    updated_at: str = ""


class ConfirmationStore:
    """单岗单步确认：同一名结算专员逐条处理。"""

    def __init__(self, audit_sink: Callable[[dict[str, Any]], None] | None = None):
        self.audit_sink = audit_sink
        self.items: dict[str, Confirmation] = {}

    def load_queue(self, queue: list[dict[str, Any]]) -> None:
        for raw in queue:
            key = str(raw["key"])
            if key in self.items:
                continue
            self.items[key] = Confirmation(
                key=key,
                row_number=int(raw["row_number"]),
                field_path=str(raw["field_path"]),
                current_value=str(raw.get("current_value") or ""),
                suggested_value=str(raw.get("suggested_value") or ""),
            )

    def _audit(
        self,
        item: Confirmation,
        event: str,
        old_value: str,
        new_value: str,
        operator: str,
        ruleset_version: str = "",
        **extra: Any,
    ) -> None:
        payload = {
            "event": event,
            "batch_ref": extra.pop("batch_ref", ""),
            "ruleset_version": ruleset_version,
            "rule_id": item.key.split(":")[0],
            "row_number": item.row_number,
            "field_path": item.field_path,
            "old_value": old_value,
            "new_value": new_value,
            "operator": operator,
            "occurred_at": _now(),
            **extra,
        }
        if self.audit_sink:
            self.audit_sink(payload)

    def get(self, key: str) -> Confirmation:
        if key not in self.items:
            raise KeyError(f"确认项不存在：{key}")
        return self.items[key]

    def adopt(self, key: str, operator: str, batch_ref: str = "", ruleset_version: str = "") -> Confirmation:
        item = self.get(key)
        old = item.new_value or item.current_value
        item.status = "accepted"
        item.new_value = item.suggested_value
        item.operator = operator
        item.updated_at = _now()
        self._audit(item, "adopt", old, item.new_value, operator, ruleset_version, batch_ref=batch_ref)
        return item

    def reject(self, key: str, operator: str, batch_ref: str = "", ruleset_version: str = "") -> Confirmation:
        item = self.get(key)
        old = item.new_value or item.current_value
        item.status = "rejected"
        item.new_value = ""
        item.operator = operator
        item.updated_at = _now()
        self._audit(item, "reject", old, old, operator, ruleset_version, batch_ref=batch_ref)
        return item

    def withdraw(self, key: str, operator: str, batch_ref: str = "", ruleset_version: str = "") -> Confirmation:
        item = self.get(key)
        if item.status != "accepted":
            raise ValueError(f"仅已采纳项可撤回：{key}")
        intermediate = item.new_value
        item.status = "pending"
        item.new_value = ""
        item.operator = operator
        item.updated_at = _now()
        self._audit(
            item, "withdraw", item.current_value, intermediate, operator,
            ruleset_version, batch_ref=batch_ref, rolled_back_value=item.current_value,
        )
        return item

    def upload_rows(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """上传包只含已确认行；按行号去重。"""
        accepted_rows = {item.row_number: item for item in self.items.values() if item.status == "accepted"}
        out: list[dict[str, Any]] = []
        for row in rows:
            row_number = int(row.get("_row_number", 0))
            item = accepted_rows.get(row_number)
            if item is None:
                continue
            clone = dict(row)
            if item.new_value:
                clone[item.field_path] = item.new_value
            out.append(clone)
        return out

    def corrections_by_row(self) -> dict[int, dict[str, str]]:
        result: dict[int, dict[str, str]] = {}
        for item in self.items.values():
            if item.status == "accepted" and item.new_value:
                result.setdefault(item.row_number, {})[item.field_path] = item.new_value
        return result

    def confirmed_row_numbers(self) -> set[int]:
        return {item.row_number for item in self.items.values() if item.status == "accepted"}

    def to_dict(self) -> dict[str, Any]:
        return {key: vars(item) for key, item in self.items.items()}


__all__ = ["Confirmation", "ConfirmationStore"]
