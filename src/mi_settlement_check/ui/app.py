"""QApplication + QSystemTrayIcon：关闭窗口不退出进程，托盘可打开/退出。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .main_window import MainWindow
from .theme import apply_theme


def create_app(argv: list[str] | None = None) -> QApplication:
    app = QApplication.instance() or QApplication(argv or [])
    apply_theme(app)
    return app  # type: ignore[return-value]


def create_tray(window: MainWindow, app: QApplication) -> QSystemTrayIcon:
    tray = QSystemTrayIcon(QIcon(), app)
    tray.setToolTip("医保结算清单合规校验")
    menu = QMenu()
    open_action = menu.addAction("打开主窗口")
    open_action.triggered.connect(window.show)  # type: ignore[attr-defined]
    quit_action = menu.addAction("退出")
    quit_action.triggered.connect(app.quit)  # type: ignore[attr-defined]
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: window.show() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)  # type: ignore[attr-defined]
    tray.show()
    return tray


def launch(ruleset_path: str | Path | None = None) -> int:
    """桌面入口：托盘常驻，主窗口可关闭但进程不退出。"""
    app = create_app()
    window = MainWindow(ruleset_path=ruleset_path)
    tray = create_tray(window, app)
    window.show()
    tray.showMessage("医保结算清单合规校验", "已常驻托盘，可拖入清单开始校验", QSystemTrayIcon.MessageIcon.Information)
    return app.exec()


__all__ = ["create_app", "create_tray", "launch", "MainWindow"]
