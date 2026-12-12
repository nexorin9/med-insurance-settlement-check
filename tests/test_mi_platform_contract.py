"""医保平台契约：签名头 / 幂等 / 预检阻断 / 回执三态。"""

import json
from pathlib import Path

import httpx
import pytest

from mi_settlement_check.adapters.mi_platform import (
    MiPlatformClient, PlatformError, PrecheckBlockedError, make_idempotency_key,
)
from mi_settlement_check.config import load_mi_settlement_config


def _config() -> object:
    return load_mi_settlement_config(
        {
            "MI_SETTLEMENT_BASE_URL": "https://mi.internal",
            "MI_SETTLEMENT_APP_KEY": "app-key",
            "MI_SETTLEMENT_APP_SECRET": "app-secret",
            "MI_SETTLEMENT_TOKEN": "token",
        }
    )


def _client(handler: object, tmp_path: object) -> MiPlatformClient:
    return MiPlatformClient(
        _config(),  # type: ignore[arg-type]
        httpx.Client(transport=httpx.MockTransport(handler)),  # type: ignore[arg-type]
        tmp_path,  # type: ignore[arg-type]
    )


def test_signature_headers_and_idempotency(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    seen: list[dict[str, str]] = []
    issued: dict[str, str] = {}
    uploads = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/precheck"):
            return httpx.Response(200, json={"passed": True, "reasons": []})
        if request.url.path.endswith("/upload"):
            uploads["n"] += 1
            seen.append(dict(request.headers))
            key = request.headers["Idempotency-Key"]
            if key not in issued:
                issued[key] = f"RECEIPT-{len(issued) + 1}"
            return httpx.Response(200, json={"receipt_no": issued[key], "status": "accepted"})
        raise AssertionError(f"未预期路径 {request.url.path}")

    client = _client(handler, tmp_path)
    key = make_idempotency_key("B1", "v1.0", "hash")
    payload = {"period": "2026-10", "region": "*", "ruleset_version": "v1.0", "row_count": 3, "file_hash": "hash"}
    client.precheck("B1", payload)
    first = client.upload("B1", b"csv", idempotency_key=key, confirmed_rows=[1, 2])
    second = client.upload("B1", b"csv", idempotency_key=key, confirmed_rows=[1, 2])
    assert second.get("skipped_as_completed") is True
    assert first["receipt_no"] == issued[key]
    assert uploads["n"] == 1 and issued[key] == first["receipt_no"]
    assert seen[0].get("x-app-key", seen[0].get("X-App-Key")) == "app-key"
    assert seen[0].get("x-signature", seen[0].get("X-Signature"))
    assert seen[0].get("authorization", seen[0].get("Authorization")) == "Bearer token"
    assert "idempotency-key" in seen[0] or "Idempotency-Key" in seen[0]


def test_precheck_failure_blocks_upload(tmp_path: Path) -> None:
    uploads = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/precheck"):
            return httpx.Response(200, json={"passed": False, "reasons": ["金额合计不符"]})
        uploads["n"] += 1
        return httpx.Response(200, json={})

    client = _client(handler, tmp_path)
    with pytest.raises(PrecheckBlockedError):
        client.submit("B2", {"period": "2026-10"}, b"csv", "key")
    assert uploads["n"] == 0
    assert (tmp_path / "B2" / "precheck_result.json").exists()


def test_receipt_three_states(tmp_path: Path) -> None:
    mapping = {
        "OK": {"status": "accepted", "receipt_no": "R-1"},
        "BACK": {"status": "returned", "reason": "诊断代码无效", "row_numbers": [2]},
        "WAIT": {"status": "unknown"},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        batch_ref = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, json=mapping.get(batch_ref, {"status": "unknown"}))

    client = _client(handler, tmp_path)
    assert client.receipt("OK")["state"] == "accepted"
    assert client.receipt("BACK")["state"] == "returned"
    assert client.receipt("WAIT")["state"] == "unknown"
    assert (tmp_path / "OK" / "receipt.json").exists()


def test_error_code_mapping() -> None:
    from mi_settlement_check.adapters.errors import classify_status, user_message

    assert classify_status(401) == "AUTH_FAILED"
    assert "预检" in user_message("PRECHECK_BLOCKED")
