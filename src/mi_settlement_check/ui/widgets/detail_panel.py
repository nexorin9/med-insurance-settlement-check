"""右侧详情面板：字段 / 现值 / 条款 / 建议改值 / 采纳·驳回·撤回。"""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
)

from .. import tokens
from ..ui_logic import can_confirm, can_withdraw, severity_label


class DetailPanel(QFrame):
    decision_made = Signal(str, str)  # action, key

    def __init__(
        self,
        confirm_store: Any | None = None,
        batch_state: str = "待导入",
        audit_sink: Callable[[dict[str, Any]], None] | None = None,
        parent: object = None,
    ):
        super().__init__(parent)  # type: ignore[arg-type]
        self.setObjectName("detailPanel")
        self.setProperty("role", "card")
        self.confirm_store = confirm_store
        self.batch_state = batch_state
        self.audit_sink = audit_sink
        self.current: Any | None = None
        self.current_key = ""
        self.ruleset_version = "v1.0"
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(tokens.SPACING[2])
        layout.setContentsMargins(
            tokens.SPACING[4], tokens.SPACING[4], tokens.SPACING[4], tokens.SPACING[4]
        )
        title = QLabel("逐条确认")
        title.setStyleSheet(f"font-size: {tokens.FONT_SIZES['lg']}px; font-weight: {tokens.FONT_WEIGHTS['semibold']};")
        layout.addWidget(title)
        self.version_label = QLabel(f"当前规则集：{self.ruleset_version}")
        self.version_label.setProperty("role", "hint")
        layout.addWidget(self.version_label)
        self.row_label = QLabel("行号：—")
        self.field_label = QLabel("字段：—")
        self.value_label = QLabel("现值：—")
        self.basis_label = QLabel("条款出处：—")
        self.basis_label.setWordWrap(True)
        self.severity_label = QLabel("严重度：—")
        for widget in (self.row_label, self.field_label, self.value_label, self.basis_label, self.severity_label):
            layout.addWidget(widget)
        layout.addWidget(QLabel("建议改值（可人工修订）"))
        self.suggestion_input = QLineEdit()
        self.suggestion_input.setPlaceholderText("按条款填写建议改值")
        layout.addWidget(self.suggestion_input)

        buttons = QHBoxLayout()
        self.adopt_button = QPushButton("采纳")
        self.reject_button = QPushButton("驳回")
        self.reject_button.setProperty("role", "secondary")
        self.withdraw_button = QPushButton("撤回")
        self.withdraw_button.setProperty("role", "danger")
        for button in (self.adopt_button, self.reject_button, self.withdraw_button):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.hint = QLabel("选中中间结果行后显示详情")
        self.hint.setProperty("role", "hint")
        layout.addWidget(self.hint)
        layout.addStretch(1)

        self.adopt_button.clicked.connect(lambda: self._decide("adopt"))  # type: ignore[attr-defined]
        self.reject_button.clicked.connect(lambda: self._decide("reject"))  # type: ignore[attr-defined]
        self.withdraw_button.clicked.connect(lambda: self._decide("withdraw"))  # type: ignore[attr-defined]
        self._refresh_buttons("pending")

    def _item_status(self) -> str:
        if self.confirm_store and self.current_key in self.confirm_store.items:
            return self.confirm_store.items[self.current_key].status
        return "pending"

    def _refresh_buttons(self, status: str) -> None:
        self.adopt_button.setEnabled(can_confirm(status, self.batch_state))
        self.reject_button.setEnabled(can_confirm(status, self.batch_state))
        self.withdraw_button.setEnabled(can_withdraw(status, self.batch_state))

    def show_violation(self, violation: Any, key: str = "") -> None:
        self.current = violation
        self.current_key = key or (
            f"{violation.rule_id}:{violation.row_number}:{violation.field_path}"
        )
        self.row_label.setText(f"行号：{violation.row_number}（掩码病例键 {violation.masked_case_key or '—'}）")
        self.field_label.setText(f"字段：{violation.field_path}")
        self.value_label.setText(f"现值：{violation.current_value}")
        self.basis_label.setText(f"条款出处：{violation.basis}")
        self.severity_label.setText(f"严重度：{severity_label(violation.severity)}")
        self.severity_label.setProperty("role", f"severity-{violation.severity}")
        self.suggestion_input.setText(violation.suggested_value or "")
        self._refresh_buttons(self._item_status())
        self.hint.setText("确认动作写审计事件；撤回需二次确认")

    def set_batch_state(self, state: str) -> None:
        self.batch_state = state
        self._refresh_buttons(self._item_status())

    def set_ruleset_version(self, version: str) -> None:
        self.ruleset_version = version
        self.version_label.setText(f"当前规则集：{version}")

    def _decide(self, action: str) -> None:
        if self.current is None or not self.confirm_store:
            return
        if action == "withdraw" and not self.confirm_store.items[self.current_key].status == "accepted":
            return
        self.confirm_store.items[self.current_key].suggested_value = self.suggestion_input.text()
        self.decision_made.emit(action, self.current_key)
        self._refresh_buttons(self._item_status())


__all__ = ["DetailPanel"]
