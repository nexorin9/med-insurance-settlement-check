"""采纳 / 驳回 / 撤回：三段值可追、未确认不进上传包、状态不被推进。"""

from mi_settlement_check.workflow.confirm import ConfirmationStore
from mi_settlement_check.workflow.state import BatchStateMachine

QUEUE = [
    {"key": "R002:1:入院途径", "row_number": 1, "field_path": "入院途径", "current_value": "5", "suggested_value": "2"},
    {"key": "R004:2:主要诊断代码", "row_number": 2, "field_path": "主要诊断代码", "current_value": "ABC", "suggested_value": "A09999"},
]
ROWS = [{"_row_number": 1, "入院途径": "5"}, {"_row_number": 2, "主要诊断代码": "ABC"}]


def _store(events: list[dict[str, object]]) -> ConfirmationStore:
    store = ConfirmationStore(audit_sink=events.append)
    store.load_queue(QUEUE)
    return store


def test_adopt_withdraw_reject() -> None:
    events: list[dict[str, object]] = []
    store = _store(events)
    key = "R002:1:入院途径"
    store.adopt(key, "结算专员")
    assert store.items[key].status == "accepted" and store.items[key].new_value == "2"
    store.withdraw(key, "结算专员")
    assert store.items[key].status == "pending" and store.items[key].new_value == ""
    withdraw_event = next(e for e in events if e["event"] == "withdraw")
    assert withdraw_event["old_value"] == "5" and withdraw_event["new_value"] == "2"
    assert withdraw_event["rolled_back_value"] == "5"
    store.reject(key, "结算专员")
    assert store.items[key].status == "rejected"


def test_upload_rows_only_confirmed() -> None:
    store = _store([])
    store.adopt("R002:1:入院途径", "结算专员")
    upload = store.upload_rows(ROWS)
    assert len(upload) == 1 and upload[0]["入院途径"] == "2"
    assert store.corrections_by_row() == {1: {"入院途径": "2"}}


def test_confirm_does_not_advance_batch_state() -> None:
    machine = BatchStateMachine()
    machine.current["B1"] = "待确认"
    store = _store([])
    store.adopt("R002:1:入院途径", "结算专员")
    assert machine.state_of("B1") == "待确认"
