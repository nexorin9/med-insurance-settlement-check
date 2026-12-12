"""三栏主窗口：顶部数值条 + 左批次树 / 中结果表 / 右详情面板 + 底部状态栏。

关键数值由校验完成事件驱动更新，不做定时刷新；关闭窗口只隐藏，托盘常驻。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from ..engine.batch import file_sha256
from ..ledger.audit import AuditLog
from ..ledger.db import default_db_path
from ..ledger.ledger import Ledger
from ..pipeline import run_validation, source_headers
from ..rules.compiler import compile_ruleset
from ..workflow.artifacts import atomic_write_json
from ..workflow.confirm import ConfirmationStore
from ..workflow.state import BatchStateMachine
from . import tokens
from .theme import apply_theme
from .ui_logic import (
    format_count, format_duration, format_hit_rate, metrics_from_summary,
    needs_destructive_confirm, responsive_layout, status_text,
)
from .widgets import BatchTree, DetailPanel, ResultTable, Toast

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class MainWindow(QMainWindow):
    validation_finished = Signal(object)
    import_failed = Signal(str)

    def __init__(
        self,
        ruleset_path: str | Path | None = None,
        confirm_store: ConfirmationStore | None = None,
        state_machine: BatchStateMachine | None = None,
        parent: object = None,
    ):
        super().__init__(parent)  # type: ignore[arg-type]
        self.setWindowTitle("医保结算清单合规校验")
        self.resize(1280, 800)
        self.ruleset_path = Path(ruleset_path or PROJECT_ROOT / "rulesets" / "settlement_v1.yaml")
        self.ruleset = compile_ruleset(self.ruleset_path)
        self.confirm_store = confirm_store or ConfirmationStore()
        self.state_machine = state_machine or BatchStateMachine()
        self.batch_ref = ""
        self.batch_state = "待导入"
        self.run_dir: Path | None = None
        self._importing = False
        self._build()
        apply_theme(self)
        self.validation_finished.connect(self._on_validation_finished)  # type: ignore[attr-defined]
        self.import_failed.connect(self._on_import_failed)  # type: ignore[attr-defined]
        self._render_state("empty")
        self.refresh_batches()

    def _build(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(
            tokens.SPACING[4], tokens.SPACING[4], tokens.SPACING[4], tokens.SPACING[4]
        )
        layout.setSpacing(tokens.SPACING[3])

        top = QHBoxLayout()
        self.import_button = QPushButton("导入清单并开始校验")
        self.import_button.setObjectName("importButton")
        self.import_button.clicked.connect(self.choose_file)  # type: ignore[attr-defined]
        self.detail_toggle = QPushButton("显示详情")
        self.detail_toggle.setProperty("role", "secondary")
        self.detail_toggle.clicked.connect(self.show_detail_drawer)  # type: ignore[attr-defined]
        self.detail_toggle.hide()
        top.addWidget(self.import_button)
        top.addWidget(self.detail_toggle)
        top.addStretch(1)
        layout.addLayout(top)

        bar = QFrame()
        bar.setProperty("role", "card")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(
            tokens.SPACING[3], tokens.SPACING[2], tokens.SPACING[3], tokens.SPACING[2]
        )
        self.metric_violations = QLabel("不合规 0 行")
        self.metric_rules = QLabel("命中 0 条规则")
        self.metric_hit_rate = QLabel("命中率 0.0%")
        self.metric_version = QLabel(f"规则集 {self.ruleset.version}")
        self.metric_duration = QLabel("耗时 —")
        for label in (self.metric_violations, self.metric_rules, self.metric_hit_rate, self.metric_version, self.metric_duration):
            label.setProperty("role", "metric")
            bar_layout.addWidget(label)
        bar_layout.addStretch(1)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        bar_layout.addWidget(self.progress)
        layout.addWidget(bar)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.batch_tree = BatchTree()
        self.result_table = ResultTable()
        self.detail_panel = DetailPanel(
            self.confirm_store, self.batch_state, self._audit_sink
        )
        self.detail_panel.set_ruleset_version(self.ruleset.version)
        self.splitter.addWidget(self.batch_tree)
        self.splitter.addWidget(self.result_table)
        self.splitter.addWidget(self.detail_panel)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 3)
        self.splitter.setStretchFactor(2, 2)
        layout.addWidget(self.splitter, 1)

        self.state_stack = QStackedWidget(self.centralWidget())
        self.state_widget = QFrame()
        self.state_widget.setProperty("role", "card")
        state_layout = QVBoxLayout(self.state_widget)
        self.state_label = QLabel("")
        self.state_label.setWordWrap(True)
        self.state_action = QPushButton("")
        self.state_action.setProperty("role", "secondary")
        self.state_action.clicked.connect(self._state_action)  # type: ignore[attr-defined]
        state_layout.addWidget(self.state_label)
        state_layout.addWidget(self.state_action)
        self.state_stack.addWidget(self.state_widget)
        self.state_stack.hide()

        self.toast = Toast(self)
        self.statusBar().showMessage(status_text(self.batch_state))
        self.setAcceptDrops(True)
        self.result_table.selectionModel().selectionChanged.connect(self._on_selection_changed)  # type: ignore[attr-defined]
        self.detail_panel.decision_made.connect(self._on_decision)  # type: ignore[attr-defined]

    def _audit_sink(self, event: dict[str, Any]) -> None:
        AuditLog(default_db_path(PROJECT_ROOT)).append({**event, "batch_ref": self.batch_ref, "ruleset_version": self.ruleset.version})

    def _render_state(self, state: str, message: str = "") -> None:
        self.state_stack.hide()
        if state == "loading":
            self.progress.show()
            self.statusBar().showMessage("导入中 · 正在归一与逐行求值")
        elif state == "empty":
            self.progress.hide()
            self.state_label.setText("尚未导入清单。把 CSV / XLSX 拖进窗口，或点上方「导入清单并开始校验」。")
            self.state_action.setText("拖入清单")
            self.state_stack.show()
            self.state_stack.raise_()
            self.statusBar().showMessage(status_text("待导入"))
        elif state == "error":
            self.progress.hide()
            self.state_label.setText(message or "导入失败，请检查文件格式与编码后重试。")
            self.state_action.setText("重试")
            self.state_stack.show()
            self.state_stack.raise_()
            self.statusBar().showMessage(f"错误：{message}")
        else:
            self.progress.hide()
            self.statusBar().showMessage(status_text(self.batch_state))

    def _state_action(self) -> None:
        if self.state_action.text() == "重试":
            self.choose_file()
        else:
            self.choose_file()

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择医保结算清单", "", "清单文件 (*.csv *.xlsx *.xlsm)")
        if path:
            self.start_import(Path(path))

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():  # type: ignore[attr-defined]
            event.acceptProposedAction()  # type: ignore[attr-defined]
        else:
            event.ignore()  # type: ignore[attr-defined]

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        urls = event.mimeData().urls()  # type: ignore[attr-defined]
        if urls:
            self.start_import(Path(urls[0].toLocalFile()))
            event.acceptProposedAction()  # type: ignore[attr-defined]

    def start_import(self, path: Path) -> None:
        if self._importing:
            self.toast.show_message("warning", "正在导入，请等待本次校验完成")
            return
        if not path.exists() or path.suffix.lower() not in (".csv", ".xlsx", ".xlsm"):
            self.import_failed.emit(f"不支持的文件：{path.name}（仅 CSV / XLSX）")
            return
        self._importing = True
        self.import_button.setEnabled(False)
        self._render_state("loading")
        try:
            run = run_validation(path, self.ruleset_path, PROJECT_ROOT / "out")
            atomic_write_json(run.out_dir / "headers.json", source_headers(run))
            atomic_write_json(
                run.out_dir / "rows.json",
                [{k: (str(v) if v is not None else "") for k, v in row.items()} for row in run.rows],
            )
            self.batch_ref = run.batch.batch_ref
            self.run_dir = run.out_dir
            self.confirm_store.load_queue(
                __import__("json").loads((run.out_dir / "queue.json").read_text(encoding="utf-8"))
            )
            ledger = Ledger(default_db_path(PROJECT_ROOT))
            ledger.upsert_batch(
                self.batch_ref, run.batch.period, run.batch.region, "已校验",
                self.ruleset.version, self.batch_ref, file_sha256(path),
            )
            try:
                self.state_machine.transition(self.batch_ref, "已导入", "结算专员", self.ruleset.version)
                self.state_machine.transition(self.batch_ref, "已校验", "结算专员", self.ruleset.version)
                self.state_machine.transition(self.batch_ref, "待确认", "结算专员", self.ruleset.version)
            except Exception:
                pass  # 重放时状态可能已推进，不因重复导入误报
            self.batch_state = "待确认"
            self.validation_finished.emit(run.result)
        except Exception as exc:  # noqa: BLE001 - 界面必须给出可读原因
            self.import_failed.emit(str(exc))
        finally:
            self._importing = False
            self.import_button.setEnabled(True)

    def _on_validation_finished(self, result: Any) -> None:
        values = metrics_from_summary(result.summary())
        self.metric_violations.setText(f"不合规 {values['violations']}")
        self.metric_rules.setText(f"命中 {values['rules']} 规则")
        self.metric_hit_rate.setText(f"命中率 {values['hit_rate']}")
        self.metric_duration.setText(f"耗时 {values['duration']}")
        self.result_table.set_violations(result.sample_violations())
        self.detail_panel.set_batch_state(self.batch_state)
        self.refresh_batches()
        self._render_state("ready")
        self.toast.show_message("success", f"校验完成：{result.total_violations} 条命中，请逐条确认")

    def _on_import_failed(self, message: str) -> None:
        self._render_state("error", message)
        self.toast.show_message("error", message)

    def _on_selection_changed(self, *args: Any) -> None:
        violation = self.result_table.selected_violation()
        if violation is not None:
            self.detail_panel.show_violation(violation)

    def _on_decision(self, action: str, key: str) -> None:
        if needs_destructive_confirm(action):
            answer = QMessageBox.question(
                self, "确认撤回", "撤回将回滚该行改值并写入审计事件，确认继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        if action == "adopt":
            self.confirm_store.adopt(key, "结算专员", self.batch_ref, self.ruleset.version)
        elif action == "reject":
            self.confirm_store.reject(key, "结算专员", self.batch_ref, self.ruleset.version)
        elif action == "withdraw":
            self.confirm_store.withdraw(key, "结算专员", self.batch_ref, self.ruleset.version)
        atomic_write_json(
            (self.run_dir or PROJECT_ROOT / "out") / "confirmations.json",
            self.confirm_store.to_dict(),
        )
        self.detail_panel._refresh_buttons(self.detail_panel._item_status())
        self.toast.show_message("success", f"已记录：{action}")

    def refresh_batches(self) -> None:
        ledger = Ledger(default_db_path(PROJECT_ROOT))
        self.batch_tree.load_batches(ledger.list_by_period("2026-10"))

    def apply_responsive(self, width: int) -> str:
        mode = responsive_layout(width)
        if mode == "compact":
            self.detail_panel.hide()
            self.detail_toggle.show()
        else:
            self.detail_panel.show()
            self.detail_toggle.hide()
        return mode

    def show_detail_drawer(self) -> None:
        self.detail_panel.show()
        self.detail_panel.raise_()

    def resizeEvent(self, event: object) -> None:  # noqa: N802
        super().resizeEvent(event)  # type: ignore[arg-type]
        central = self.centralWidget()
        if central is not None:
            self.state_stack.setGeometry(central.rect())
        self.apply_responsive(self.width())

    def closeEvent(self, event: object) -> None:  # noqa: N802
        """托盘常驻：关闭窗口只隐藏，不退出进程。"""
        event.ignore()  # type: ignore[attr-defined]
        self.hide()


__all__ = ["MainWindow"]
