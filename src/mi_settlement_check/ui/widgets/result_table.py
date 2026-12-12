"""结果表：QTableView + QAbstractTableModel（不用 QTableWidget 逐格塞数据）。"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QAbstractTableModel, Qt
from PySide6.QtWidgets import QHeaderView, QTableView

from .. import tokens

COLUMNS = ["行号", "字段", "现值", "规则", "条款出处", "严重度", "建议改值"]


class ViolationTableModel(QAbstractTableModel):
    def __init__(self, violations: list[Any] | None = None, parent: object = None):
        super().__init__(parent)  # type: ignore[arg-type]
        self.violations = list(violations or [])

    def rowCount(self, parent: object = None) -> int:  # noqa: N802
        return len(self.violations)

    def columnCount(self, parent: object = None) -> int:  # noqa: N802
        return len(COLUMNS)

    def data(self, index: object, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not hasattr(index, "isValid") or not index.isValid():  # type: ignore[attr-defined]
            return None
        row, col = index.row(), index.column()  # type: ignore[attr-defined]
        if row >= len(self.violations):
            return None
        violation = self.violations[row]
        values = [
            violation.row_number,
            violation.field_path,
            violation.current_value,
            violation.rule_id,
            violation.basis,
            tokens.SEVERITY_LABEL.get(violation.severity, violation.severity),
            violation.suggested_value or violation.suggestion_direction,
        ]
        if role == Qt.ItemDataRole.DisplayRole:
            return str(values[col])
        if role == Qt.ItemDataRole.TextAlignmentRole and col in (0, 3, 5):
            return Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
        return None

    def headerData(self, section: int, orientation: int, role: int = Qt.ItemDataRole.DisplayRole) -> Any:  # noqa: N802
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            return COLUMNS[section]
        return str(section + 1)


class ResultTable(QTableView):
    def __init__(self, parent: object = None):
        super().__init__(parent)  # type: ignore[arg-type]
        self.model = ViolationTableModel(parent=self)
        self.setModel(self.model)
        self.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.horizontalHeader().setFixedHeight(tokens.TABLE_HEADER_HEIGHT)
        self.setStyleSheet(f"QTableView {{ font-family: {tokens.MONO_FAMILY}; font-size: {tokens.FONT_SIZES['sm']}px; }}")

    def set_violations(self, violations: list[Any]) -> None:
        self.model.violations = list(violations)
        self.model.layoutChanged.emit()  # type: ignore[attr-defined]

    def selected_violation(self) -> Any | None:
        indexes = self.selectionModel().selectedRows()  # type: ignore[attr-defined]
        if not indexes:
            return None
        row = indexes[0].row()
        return self.model.violations[row] if row < len(self.model.violations) else None


__all__ = ["COLUMNS", "ResultTable", "ViolationTableModel"]
