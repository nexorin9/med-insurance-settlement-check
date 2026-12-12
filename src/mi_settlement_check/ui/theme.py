"""QSS 主题生成：所有色值来自 tokens.py，业务代码不写死色值。

覆盖十类以上控件，包含 hover / pressed / disabled / focus 与明暗两套模式。
参考：uis/qdarkstyle 的 QSS 变量化写法、uis/pyqt-fluent-widgets 的视觉层级
（仅参考结构与视觉，不搬运 GPL 代码）。
"""

from __future__ import annotations

from . import tokens


def palette(dark: bool = False) -> dict[str, str]:
    if dark:
        return {
            "primary": tokens.PRIMARY,
            "primary_hover": tokens.PRIMARY_HOVER,
            "primary_active": tokens.PRIMARY_ACTIVE,
            "success": tokens.SUCCESS,
            "warning": tokens.WARNING,
            "danger": tokens.DANGER,
            "bg_page": tokens.DARK_BG,
            "bg_card": tokens.DARK_CARD,
            "border": tokens.DARK_BORDER,
            "text": tokens.DARK_TEXT,
            "text_secondary": tokens.TEXT_SECONDARY,
            "placeholder": tokens.TEXT_PLACEHOLDER,
        }
    return {
        "primary": tokens.PRIMARY,
        "primary_hover": tokens.PRIMARY_HOVER,
        "primary_active": tokens.PRIMARY_ACTIVE,
        "success": tokens.SUCCESS,
        "warning": tokens.WARNING,
        "danger": tokens.DANGER,
        "bg_page": tokens.BG_PAGE,
        "bg_card": tokens.BG_CARD,
        "border": tokens.BORDER,
        "text": tokens.TEXT_PRIMARY,
        "text_secondary": tokens.TEXT_SECONDARY,
        "placeholder": tokens.TEXT_PLACEHOLDER,
    }


def build_qss(dark: bool = False) -> str:
    c = palette(dark)
    s = tokens.SPACING
    f = tokens.FONT_SIZES
    r = tokens.RADIUS
    return f"""
/* 由 mi_settlement_check.ui.theme 生成；色值来自 tokens.py */
QWidget {{ background: {c['bg_page']}; color: {c['text']}; font-family: {tokens.FONT_FAMILY}; font-size: {f['base']}px; }}
QMainWindow::separator {{ background: {c['border']}; width: {tokens.BORDER_WIDTH}px; }}
QLabel[role="metric"] {{ font-size: {f['2xl']}px; font-weight: {tokens.FONT_WEIGHTS['semibold']}; color: {c['primary']}; }}
QLabel[role="hint"] {{ color: {c['text_secondary']}; font-size: {f['xs']}px; }}
QPushButton {{
  background: {c['primary']}; color: {c['bg_card']}; border: {tokens.BORDER_WIDTH}px solid {c['primary']};
  border-radius: {r}px; min-height: 32px; padding: {s[1]}px {s[3]}px;
}}
QPushButton:hover {{ background: {c['primary_hover']}; border-color: {c['primary_hover']}; }}
QPushButton:pressed {{ background: {c['primary_active']}; border-color: {c['primary_active']}; padding-top: {s[2]}px; }}
QPushButton:disabled {{ background: {c['border']}; color: {c['placeholder']}; border-color: {c['border']}; }}
QPushButton:focus {{ outline: 2px solid {c['primary']}; outline-offset: 2px; border: 2px solid {c['primary']}; }}
QPushButton[role="secondary"] {{ background: {c['bg_card']}; color: {c['primary']}; border-color: {c['border']}; }}
QPushButton[role="danger"] {{ background: {c['danger']}; color: {c['bg_card']}; border-color: {c['danger']}; }}
QLineEdit, QComboBox, QSpinBox {{
  background: {c['bg_card']}; color: {c['text']}; border: {tokens.BORDER_WIDTH}px solid {c['border']};
  border-radius: {r}px; padding: {s[1]}px {s[2]}px; min-height: 32px; selection-background-color: {c['primary']};
}}
QLineEdit:hover, QComboBox:hover {{ border-color: {c['primary_hover']}; }}
QLineEdit:focus, QComboBox:focus {{ border: 2px solid {c['primary']}; outline: 2px solid {c['primary']}; }}
QLineEdit:disabled, QComboBox:disabled {{ background: {c['bg_page']}; color: {c['placeholder']}; }}
QLineEdit[state="error"] {{ border-color: {c['danger']}; }}
QTableView, QTreeWidget {{
  background: {c['bg_card']}; color: {c['text']}; border: {tokens.BORDER_WIDTH}px solid {c['border']};
  border-radius: {r}px; gridline-color: {c['border']}; selection-background-color: {c['primary']};
  selection-color: {c['bg_card']}; alternate-background-color: {c['bg_page']};
}}
QTableView::item:hover, QTreeWidget::item:hover {{ background: {c['bg_page']}; }}
QTableView::item:selected, QTreeWidget::item:selected {{ background: {c['primary']}; color: {c['bg_card']}; }}
QHeaderView::section {{
  background: {c['bg_page']}; color: {c['text_secondary']}; border: 0;
  border-bottom: {tokens.BORDER_WIDTH}px solid {c['border']}; padding: {s[1]}px {s[2]}px;
  font-size: {f['xs']}px; font-weight: {tokens.FONT_WEIGHTS['medium']};
}}
QTabBar::tab {{ background: {c['bg_card']}; color: {c['text_secondary']}; padding: {s[2]}px {s[4]}px; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {c['primary']}; border-bottom: 2px solid {c['primary']}; }}
QTabBar::tab:hover {{ color: {c['text']}; }}
QScrollBar:vertical {{ background: {c['bg_page']}; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 5px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: {c['primary']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QToolTip {{ background: {c['bg_card']}; color: {c['text']}; border: {tokens.BORDER_WIDTH}px solid {c['border']}; padding: {s[1]}px; }}
QCheckBox {{ color: {c['text']}; spacing: {s[1]}px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: {tokens.BORDER_WIDTH}px solid {c['border']}; border-radius: 3px; background: {c['bg_card']}; }}
QCheckBox::indicator:checked {{ background: {c['primary']}; border-color: {c['primary']}; }}
QCheckBox:focus {{ outline: 2px solid {c['primary']}; }}
QProgressBar {{ background: {c['bg_page']}; border: {tokens.BORDER_WIDTH}px solid {c['border']}; border-radius: {r}px; height: 8px; text-align: center; }}
QProgressBar::chunk {{ background: {c['primary']}; border-radius: {r}px; }}
QStatusBar {{ background: {c['bg_card']}; color: {c['text_secondary']}; border-top: {tokens.BORDER_WIDTH}px solid {c['border']}; }}
QDockWidget::title {{ background: {c['bg_page']}; color: {c['text']}; padding: {s[1]}px; }}
QFrame[role="card"] {{ background: {c['bg_card']}; border: {tokens.BORDER_WIDTH}px solid {c['border']}; border-radius: {r}px; }}
QLabel[role="severity-blocker"] {{ color: {c['danger']}; font-weight: {tokens.FONT_WEIGHTS['semibold']}; }}
QLabel[role="severity-major"] {{ color: {c['warning']}; font-weight: {tokens.FONT_WEIGHTS['medium']}; }}
QLabel[role="severity-minor"] {{ color: {c['text_secondary']}; }}
"""


def apply_theme(app: object, dark: bool = False) -> str:
    qss = build_qss(dark)
    app.setStyleSheet(qss)  # type: ignore[attr-defined]
    return qss


__all__ = ["apply_theme", "build_qss", "palette"]
