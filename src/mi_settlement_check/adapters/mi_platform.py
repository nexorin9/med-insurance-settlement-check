"""医保平台客户端：预检 POST / 上传 POST / 回执 GET。

真实协议与字段规范：base_url / token / appKey / appSecret 全部从环境变量读取；
替身只允许出现在测试层。预检失败整批阻断；上传带幂等键与签名；
回执三态归一为 accepted / returned / unknown，未知态不推进业务状态。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from ..config import MiSettlementConfig, load_mi_settlement_config
from ..workflow.artifacts import atomic_write_json
from . import errors
from .signing import json_body, sign_headers


class PlatformError(RuntimeError):
    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(errors.user_message(code, detail))


class PrecheckBlockedError(PlatformError):
    pass


def make_idempotency_key(batch_ref: str, ruleset_version: str, file_hash: str) -> str:
    raw = f"{batch_ref}|{ruleset_version}|{file_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class MiPlatformClient:
    """医保平台正式出站客户端。"""

    config: MiSettlementConfig | None = None
    client: httpx.Client | None = None
    out_dir: str | Path | None = None

    def __post_init__(self) -> None:
        self.config = self.config or load_mi_settlement_config()
        self._owns_client = self.client is None
        self.client = self.client or httpx.Client(timeout=self.config.timeout)

    def close(self) -> None:
        if self._owns_client and self.client is not None:
            self.client.close()

    def _headers(self, body: bytes, idempotency_key: str = "") -> dict[str, str]:
        config = self.config
        assert config is not None
        headers = {
            "Authorization": f"Bearer {config.token}",
            "Content-Type": "application/json",
            **sign_headers(config.app_key, config.app_secret, body),
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    def _request(self, method: str, url: str, *, body: bytes | None = None, headers: dict[str, str]) -> dict[str, Any]:
        assert self.client is not None
        try:
            response = self.client.request(method, url, content=body, headers=headers)
        except httpx.TimeoutException as exc:
            raise PlatformError("TIMEOUT", str(exc)) from exc
        except httpx.NetworkError as exc:
            raise PlatformError("NETWORK", str(exc)) from exc
        if response.status_code >= 400:
            code = errors.classify_status(response.status_code)
            raise PlatformError(code, f"HTTP {response.status_code}: {response.text[:200]}")
        try:
            data = response.json()
        except ValueError as exc:
            raise PlatformError("BAD_REQUEST", f"上游响应不是 JSON：{exc}") from exc
        if not isinstance(data, dict):
            raise PlatformError("BAD_REQUEST", "上游响应必须是 JSON 对象")
        return data

    def precheck(self, batch_ref: str, payload: dict[str, Any], store_result: bool = True) -> dict[str, Any]:
        """POST /api/v1/settlement/precheck；不合规则整批阻断并保留上游原因。"""
        assert self.config is not None
        body = json_body(
            {
                "batch_ref": batch_ref,
                "period": payload.get("period", ""),
                "region": payload.get("region", ""),
                "ruleset_version": payload.get("ruleset_version", ""),
                "row_count": int(payload.get("row_count", 0)),
                "file_hash": payload.get("file_hash", ""),
                "idempotency_key": payload.get("idempotency_key", ""),
                "checked_at": _now(),
            }
        )
        result = self._request(
            "POST", self.config.precheck_url, body=body, headers=self._headers(body)
        )
        normalized = {
            "batch_ref": batch_ref,
            "passed": bool(result.get("passed", False)),
            "reasons": result.get("reasons") or [],
            "raw": result,
        }
        if store_result and self.out_dir:
            atomic_write_json(Path(self.out_dir) / batch_ref / "precheck_result.json", normalized)
        if not normalized["passed"]:
            raise PrecheckBlockedError(
                "PRECHECK_BLOCKED", "; ".join(map(str, normalized["reasons"])) or "上游未给出原因"
            )
        return normalized

    def upload(
        self,
        batch_ref: str,
        file_bytes: bytes,
        *,
        idempotency_key: str,
        confirmed_rows: list[int] | None = None,
        resume: bool = True,
    ) -> dict[str, Any]:
        """POST /api/v1/settlement/upload：签名 + 幂等键 + 断点续跑。"""
        assert self.config is not None
        progress_path = (
            Path(self.out_dir) / batch_ref / "upload_progress.json" if self.out_dir else None
        )
        completed = set[int]()
        if resume and progress_path and progress_path.exists():
            saved = json.loads(progress_path.read_text(encoding="utf-8"))
            completed = {int(k) for k, v in saved.items() if v == "success"}
        pending_rows = [
            row for row in (confirmed_rows or []) if int(row) not in completed
        ]
        if confirmed_rows is not None and not pending_rows:
            return {"batch_ref": batch_ref, "skipped_as_completed": True, "idempotency_key": idempotency_key}
        body = json_body(
            {
                "batch_ref": batch_ref,
                "idempotency_key": idempotency_key,
                "file_sha256": hashlib.sha256(file_bytes).hexdigest(),
                "file_b64": __import__("base64").b64encode(file_bytes).decode("ascii"),
                "confirmed_rows": pending_rows,
                "uploaded_at": _now(),
            }
        )
        result = self._request(
            "POST", self.config.upload_url,
            body=body,
            headers=self._headers(body, idempotency_key),
        )
        if progress_path:
            progress = {
                str(row): "success" for row in (confirmed_rows or pending_rows)
            }
            atomic_write_json(progress_path, progress)
        return result

    def receipt(self, batch_ref: str, store_result: bool = True) -> dict[str, Any]:
        """GET /api/v1/settlement/receipts/{batch_ref}；三态归一。"""
        assert self.config is not None
        result = self._request(
            "GET",
            self.config.receipt_url(batch_ref),
            headers=self._headers(b"", make_idempotency_key(batch_ref, "receipt", "")),
        )
        status = str(result.get("status") or "unknown").lower()
        normalized = {
            "batch_ref": batch_ref,
            "state": status if status in ("accepted", "returned") else "unknown",
            "receipt_no": str(result.get("receipt_no") or ""),
            "accepted_at": str(result.get("accepted_at") or ""),
            "reason": str(result.get("reason") or ""),
            "row_numbers": result.get("row_numbers") or [],
            "raw": result,
        }
        if store_result and self.out_dir:
            atomic_write_json(Path(self.out_dir) / batch_ref / "receipt.json", normalized)
        return normalized

    def submit(
        self,
        batch_ref: str,
        payload: dict[str, Any],
        file_bytes: bytes,
        idempotency_key: str,
        confirmed_rows: list[int] | None = None,
    ) -> dict[str, Any]:
        """先预检再上传；预检失败时上传调用计数保持为 0。"""
        self.precheck(batch_ref, payload)
        return self.upload(
            batch_ref, file_bytes,
            idempotency_key=idempotency_key, confirmed_rows=confirmed_rows,
        )


__all__ = [
    "MiPlatformClient", "PlatformError", "PrecheckBlockedError", "make_idempotency_key",
]
