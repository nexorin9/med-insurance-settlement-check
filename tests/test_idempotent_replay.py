"""幂等重放：结果一致、审计不重复、上传不二次受理。"""

from pathlib import Path

import httpx

from mi_settlement_check.adapters.mi_platform import MiPlatformClient, make_idempotency_key
from mi_settlement_check.config import load_mi_settlement_config
from mi_settlement_check.ledger.audit import AuditLog
from mi_settlement_check.ledger.db import default_db_path
from mi_settlement_check.pipeline import run_validation

BATCH_REF = "IDEMPOTENT-BATCH"


def test_replay_keeps_results_and_audit_count(sample_csv: Path, ruleset_path: Path, tmp_path: Path) -> None:
    first = run_validation(sample_csv, ruleset_path, tmp_path / "out", batch_ref=BATCH_REF)
    second = run_validation(sample_csv, ruleset_path, tmp_path / "out", batch_ref=BATCH_REF)
    assert first.result.total_violations == second.result.total_violations
    assert first.result.per_rule_counts == second.result.per_rule_counts
    log = AuditLog(default_db_path(Path(__file__).resolve().parents[1]))
    assert log.count_validation_events(BATCH_REF) == 1


def test_upload_replay_does_not_issue_second_request(tmp_path: Path) -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json={"receipt_no": "R-SAME"})

    config = load_mi_settlement_config(
        {
            "MI_SETTLEMENT_BASE_URL": "https://mi.internal",
            "MI_SETTLEMENT_APP_KEY": "k", "MI_SETTLEMENT_APP_SECRET": "s", "MI_SETTLEMENT_TOKEN": "t",
        }
    )
    client = MiPlatformClient(
        config, httpx.Client(transport=httpx.MockTransport(handler)), tmp_path
    )
    key = make_idempotency_key("B9", "v1.0", "hash")
    first = client.upload("B9", b"csv", idempotency_key=key, confirmed_rows=[1, 2])
    second = client.upload("B9", b"csv", idempotency_key=key, confirmed_rows=[1, 2])
    assert calls["n"] == 1
    assert second.get("skipped_as_completed") is True
    assert first["receipt_no"] == "R-SAME"
