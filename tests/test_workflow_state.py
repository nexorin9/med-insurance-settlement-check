"""批次 9 态状态机、非法迁移留痕、退回可编辑与歧义安全阀。"""

import pytest

from mi_settlement_check.workflow.state import (
    PRIMARY_STATES, BatchStateMachine, IllegalTransitionError, resolve_state,
)


def test_legal_sequence() -> None:
    machine = BatchStateMachine()
    batch = "B1"
    assert machine.state_of(batch) == "待导入"
    for _ in range(len(PRIMARY_STATES) - 1):
        machine.advance(batch)
    assert machine.state_of(batch) == "已回执"
    assert len(machine.events) == 8


def test_illegal_transition_leaves_audit() -> None:
    events: list[dict[str, object]] = []
    machine = BatchStateMachine(audit_sink=events.append)
    with pytest.raises(IllegalTransitionError):
        machine.transition("B2", "已提交")
    assert events and events[-1]["event"] == "illegal_transition"


def test_returned_can_edit_and_resubmit() -> None:
    machine = BatchStateMachine()
    for _ in range(7):
        machine.advance("B3")
    assert machine.state_of("B3") == "已提交"
    machine.return_for_edit("B3", "平台退回：诊断代码无效")
    assert machine.state_of("B3") == "已导入"
    for _ in range(6):
        machine.advance("B3")
    assert machine.state_of("B3") == "已提交"


def test_ambiguous_state_returns_none() -> None:
    assert resolve_state([]) is None
    assert resolve_state(["已校验", "待确认"]) is None
    assert resolve_state(["已校验"]) == "已校验"
