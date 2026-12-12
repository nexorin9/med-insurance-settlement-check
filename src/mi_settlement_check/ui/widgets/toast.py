"""Toast：成功 / 警告 / 失败三类，自动消失且可手动关闭。

不使用轮询定时器：用 QPropertyAnimation 的时长与 finished 信号实现淡出。
"""

from __future__ import annotations

from PySide6.QtCore import QPropertyAnimation, QEasingCurve
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from .. import tokens

TOAST_COLORS = {
    "success": tokens.SUCCESS,
    "warning": tokens.WARNING,
    "error": tokens.DANGER,
}


class Toast(QFrame):
    def __init__(self, parent: object = None):
        super().__init__(parent)  # type: ignore[arg-type]
        self.setObjectName("toast")
        self.setProperty("role", "card")
        self.setWindowOpacity(1.0)
        layout = QHBoxLayout(self)
        self.label = QLabel("")
        self.label.setWordWrap(True)
        self.close_button = QPushButton("关闭")
        self.close_button.setProperty("role", "secondary")
        layout.addWidget(self.label, 1)
        layout.addWidget(self.close_button)
        self.close_button.clicked.connect(self.hide)  # type: ignore[attr-defined]
        self._animation: QPropertyAnimation | None = None

    def show_message(self, kind: str, text: str) -> None:
        color = TOAST_COLORS.get(kind, tokens.PRIMARY)
        self.label.setText(text)
        self.setStyleSheet(
            f"QFrame[role='card'] {{ border-left: 4px solid {color}; "
            f"background: {tokens.BG_CARD}; color: {tokens.TEXT_PRIMARY}; }}"
        )
        self.show()
        self.raise_()
        if self._animation is not None:
            self._animation.stop()
        self._animation = QPropertyAnimation(self, b"windowOpacity")
        self._animation.setDuration(tokens.TOAST_DURATION_MS)
        self._animation.setStartValue(1.0)
        self._animation.setEndValue(0.0)
        self._animation.setEasingCurve(QEasingCurve.Type.InQuad)
        self._animation.finished.connect(self._finished)  # type: ignore[attr-defined]
        self._animation.start()

    def _finished(self) -> None:
        self.hide()
        self.setWindowOpacity(1.0)


__all__ = ["TOAST_COLORS", "Toast"]
