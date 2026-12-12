"""设计 token、四态枚举与无硬编码色值。"""

import re
from pathlib import Path

from mi_settlement_check.ui import tokens

UI_DIR = Path(__file__).resolve().parents[1] / "src" / "mi_settlement_check" / "ui"
HEX = re.compile(r"#[0-9A-Fa-f]{6}\b")


def test_palette_and_scale() -> None:
    assert tokens.PRIMARY == "#1F5FA8"
    assert tokens.SUCCESS == "#2E7D5B"
    assert tokens.WARNING == "#B7791F"
    assert tokens.DANGER == "#B03A3A"
    assert tokens.SPACING[4] == 16 and tokens.SPACING[8] == 32
    assert tokens.FONT_SIZES["base"] == 14 and tokens.FONT_SIZES["xs"] == 12


def test_four_states_and_component_style_tables() -> None:
    assert {"hover", "active", "disabled", "loading"} <= set(tokens.COMPONENT_STATES)
    for table in (tokens.BUTTON_STATES, tokens.INPUT_STATES, tokens.TABLE_STATES):
        assert {"default", "hover", "active", "disabled", "loading"} <= set(table)


def test_no_hardcoded_hex_outside_tokens() -> None:
    offenders = []
    for path in UI_DIR.rglob("*.py"):
        if path.name == "tokens.py":
            continue
        if HEX.search(path.read_text(encoding="utf-8")):
            offenders.append(path.name)
    assert offenders == []


def test_visual_target_card_exists() -> None:
    concepts = Path(__file__).resolve().parents[1] / "docs" / "concepts"
    assert any(concepts.glob("*.md"))
