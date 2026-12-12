"""确认回写、产物渲染与状态机（M6）。"""

from .artifacts import (
    atomic_write_json,
    atomic_write_text,
    build_confirmation_queue,
    scan_directory,
    scan_sensitive,
    write_diff,
    write_fixed_csv,
    write_receipt,
)
from .confirm import Confirmation, ConfirmationStore
from .render import render_diff
from .state import BatchStateMachine, IllegalTransitionError, resolve_state

__all__ = [
    "Confirmation", "ConfirmationStore", "BatchStateMachine", "IllegalTransitionError",
    "render_diff", "write_diff", "write_fixed_csv", "write_receipt", "atomic_write_text",
    "atomic_write_json", "scan_sensitive", "scan_directory", "build_confirmation_queue",
    "resolve_state",
]
