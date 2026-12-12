"""桌面主窗口离屏冒烟：三栏 / 托盘 / 事件驱动数值条 / 无 QTimer 轮询。"""

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from mi_settlement_check.ui.app import create_tray
from mi_settlement_check.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


def test_window_structure_and_tray(app: QApplication, ruleset_path: Path) -> None:
    window = MainWindow(ruleset_path=ruleset_path)
    assert window.windowTitle() == "医保结算清单合规校验"
    assert window.splitter.count() == 3
    assert window.metric_violations.text().startswith("不合规")
    assert type(create_tray(window, app)).__name__ == "QSystemTrayIcon"
    assert window.apply_responsive(768) == "compact"
    assert window.detail_panel.isHidden()
    assert window.apply_responsive(1280) == "wide"
    assert not window.detail_panel.isHidden()
    window.close()
    assert window.isHidden()


def test_validation_event_updates_metrics(app: QApplication, ruleset_path: Path, sample_csv: Path) -> None:
    window = MainWindow(ruleset_path=ruleset_path)
    window.start_import(sample_csv)
    assert "不合规" in window.metric_violations.text()
    assert "0 行" not in window.metric_violations.text()
    assert window.result_table.model.rowCount() > 0
    assert window.batch_ref and window.run_dir is not None


def test_no_timer_polling_in_ui() -> None:
    ui_dir = Path(__file__).resolve().parents[1] / "src" / "mi_settlement_check" / "ui"
    sources = "\n".join(p.read_text(encoding="utf-8") for p in ui_dir.rglob("*.py"))
    assert "QTimer" not in sources
