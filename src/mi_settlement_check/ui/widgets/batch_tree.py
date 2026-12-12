"""左栏批次树：从台账读取历史批次（同一结算期归档）。"""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

from ..ui_logic import status_text


class BatchTree(QTreeWidget):
    def __init__(self, parent: object = None):
        super().__init__(parent)  # type: ignore[arg-type]
        self.setObjectName("batchTree")
        self.setHeaderLabels(["结算期 / 批次", "状态"])
        self.setRootIsDecorated(False)
        self.setAlternatingRowColors(True)

    def load_batches(self, batches: list[dict[str, Any]]) -> None:
        self.clear()
        grouped: dict[str, list[dict[str, Any]]] = {}
        for batch in batches:
            grouped.setdefault(str(batch.get("period", "未分组")), []).append(batch)
        for period in sorted(grouped):
            parent = QTreeWidgetItem([period, f"{len(grouped[period])} 批"])
            for batch in grouped[period]:
                child = QTreeWidgetItem([
                    str(batch.get("batch_ref", "")),
                    status_text(str(batch.get("status", "待导入"))),
                ])
                parent.addChild(child)
            self.addTopLevelItem(parent)
        self.expandAll()


__all__ = ["BatchTree"]
