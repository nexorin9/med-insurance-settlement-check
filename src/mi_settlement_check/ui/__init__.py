"""桌面 UI（M8）：令牌、主题、托盘与三栏主窗口。"""

from .app import create_app, create_tray, launch
from .main_window import MainWindow
from .tokens import COLORS, COMPONENT_STATES, ComponentState
from .ui_logic import (
    can_confirm, can_withdraw, format_count, format_duration, format_hit_rate,
    needs_destructive_confirm, responsive_layout, status_text,
)

__all__ = [
    "MainWindow", "create_app", "create_tray", "launch",
    "COLORS", "ComponentState", "COMPONENT_STATES", "format_count",
    "format_hit_rate", "format_duration", "status_text", "can_confirm",
    "can_withdraw", "needs_destructive_confirm", "responsive_layout",
]
