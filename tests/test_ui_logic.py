"""UI 纯逻辑：数值格式化、状态文案、按钮启用与破坏性确认。"""

from mi_settlement_check.ui.ui_logic import (
    can_confirm, can_withdraw, format_count, format_duration, format_hit_rate,
    metrics_from_summary, needs_destructive_confirm, responsive_layout, status_text,
)


def test_formatters() -> None:
    assert format_count(1234) == "1,234 行"
    assert format_hit_rate(1, 8) == "12.5%"
    assert format_hit_rate(0, 0) == "0.0%"
    assert format_duration(870) == "870 ms"
    assert format_duration(1500) == "1.5 s"


def test_status_text_matches_cli_vocabulary() -> None:
    assert "待确认" in status_text("待确认")
    assert "被退回" in status_text("被退回")


def test_button_enable_conditions() -> None:
    assert can_confirm("pending", "已校验")
    assert not can_confirm("accepted", "已校验")
    assert not can_confirm("pending", "已提交")
    assert can_withdraw("accepted", "待确认")
    assert not can_withdraw("pending", "待确认")


def test_destructive_confirm_and_responsive() -> None:
    assert needs_destructive_confirm("withdraw")
    assert not needs_destructive_confirm("adopt")
    assert responsive_layout(1280) == "wide"
    assert responsive_layout(768) == "compact"


def test_metrics_from_summary() -> None:
    values = metrics_from_summary(
        {"violation_count": 3, "per_rule_counts": {"R1": 1, "R2": 2}, "hit_row_count": 2, "total_rows": 10, "total_elapsed_ms": 200}
    )
    assert values["violations"] == "3 行"
    assert values["rules"] == "2 行"
    assert values["hit_rate"] == "20.0%"
