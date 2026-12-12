"""设计令牌（唯一允许出现十六进制色值的源码文件）。

依据：uis/UI_BASELINE.md（令牌先行 / 一屏一个主角 / 七态齐备）、
uis/ant-design 的中后台密度、uis/qdarkstyle 的 QSS 变量化写法。

UI 业务代码不得写死色值；派生主题请改本文件。
"""

from __future__ import annotations

from enum import Enum

# 主色与语义色（任务书锁定值）
PRIMARY = "#1F5FA8"
PRIMARY_HOVER = "#184E8B"
PRIMARY_ACTIVE = "#123D70"
SUCCESS = "#2E7D5B"
WARNING = "#B7791F"
DANGER = "#B03A3A"

# 中性色（UI_BASELINE §四）
BG_PAGE = "#F7F8F8"
BG_CARD = "#FFFFFF"
BORDER = "#E3E7EA"
TEXT_PRIMARY = "#1A1F24"
TEXT_SECONDARY = "#5B6670"
TEXT_PLACEHOLDER = "#98A2AC"
DARK_BG = "#1E2430"
DARK_CARD = "#2A3140"
DARK_TEXT = "#E6EAF0"
DARK_BORDER = "#3A4354"

COLORS = {
    "primary": PRIMARY,
    "primary_hover": PRIMARY_HOVER,
    "primary_active": PRIMARY_ACTIVE,
    "success": SUCCESS,
    "warning": WARNING,
    "danger": DANGER,
    "bg_page": BG_PAGE,
    "bg_card": BG_CARD,
    "border": BORDER,
    "text": TEXT_PRIMARY,
    "text_secondary": TEXT_SECONDARY,
    "placeholder": TEXT_PLACEHOLDER,
    "dark_bg": DARK_BG,
    "dark_card": DARK_CARD,
    "dark_text": DARK_TEXT,
    "dark_border": DARK_BORDER,
}

# 8px 主栅格（4px 基准）
SPACING = {1: 4, 2: 8, 3: 12, 4: 16, 5: 20, 6: 24, 8: 32, 10: 40}

# 字号阶梯：中文界面密度，正文 14px
FONT_SIZES = {
    "2xs": 11, "xs": 12, "sm": 13, "base": 14,
    "lg": 16, "xl": 20, "2xl": 26, "3xl": 32,
}
FONT_WEIGHTS = {"regular": 400, "medium": 500, "semibold": 600}
FONT_FAMILY = "'Microsoft YaHei', 'PingFang SC', 'Source Han Sans SC', sans-serif"
MONO_FAMILY = "'Consolas', 'SF Mono', monospace"

RADIUS = 6
BORDER_WIDTH = 1
DURATION = {"press": 120, "hover": 180, "panel": 240, "view": 320}
TOAST_DURATION_MS = 4000

# 表格行高与表头
TABLE_ROW_HEIGHT = 36
TABLE_HEADER_HEIGHT = 40

# 控件四态 + 基线要求的焦点/空/错态
class ComponentState(str, Enum):
    DEFAULT = "default"
    HOVER = "hover"
    ACTIVE = "active"
    DISABLED = "disabled"
    LOADING = "loading"
    FOCUS = "focus"
    EMPTY = "empty"
    ERROR = "error"


COMPONENT_STATES = tuple(state.value for state in ComponentState)

BUTTON_STATES = {
    "default": {"background": "primary", "color": "bg_card", "border": "primary"},
    "hover": {"background": "primary_hover", "color": "bg_card", "border": "primary_hover"},
    "active": {"background": "primary_active", "color": "bg_card", "border": "primary_active"},
    "disabled": {"background": "border", "color": "placeholder", "border": "border"},
    "loading": {"background": "primary_hover", "color": "bg_card", "border": "primary"},
    "focus": {"background": "primary", "color": "bg_card", "border": "primary"},
}
INPUT_STATES = {
    "default": {"background": "bg_card", "color": "text", "border": "border"},
    "hover": {"background": "bg_card", "color": "text", "border": "primary"},
    "active": {"background": "bg_card", "color": "text", "border": "primary"},
    "disabled": {"background": "bg_page", "color": "placeholder", "border": "border"},
    "loading": {"background": "bg_page", "color": "text_secondary", "border": "border"},
    "focus": {"background": "bg_card", "color": "text", "border": "primary"},
}
TABLE_STATES = {
    "default": {"background": "bg_card", "color": "text", "border": "border"},
    "hover": {"background": "bg_page", "color": "text", "border": "border"},
    "active": {"background": "bg_card", "color": "primary", "border": "primary"},
    "disabled": {"background": "bg_page", "color": "placeholder", "border": "border"},
    "loading": {"background": "bg_page", "color": "text_secondary", "border": "border"},
    "focus": {"background": "bg_card", "color": "text", "border": "primary"},
    "empty": {"background": "bg_card", "color": "text_secondary", "border": "border"},
    "error": {"background": "bg_card", "color": "danger", "border": "danger"},
}

SEVERITY_LABEL = {"blocker": "阻断", "major": "重要", "minor": "提示"}


def color(name: str) -> str:
    if name not in COLORS:
        raise KeyError(f"未知颜色令牌：{name}")
    return COLORS[name]


__all__ = [
    "COLORS", "ComponentState", "COMPONENT_STATES", "BUTTON_STATES", "INPUT_STATES",
    "TABLE_STATES", "DURATION", "FONT_FAMILY", "FONT_SIZES", "FONT_WEIGHTS",
    "MONO_FAMILY", "RADIUS", "SPACING", "TABLE_HEADER_HEIGHT", "TABLE_ROW_HEIGHT",
    "TOAST_DURATION_MS", "SEVERITY_LABEL", "color",
]
