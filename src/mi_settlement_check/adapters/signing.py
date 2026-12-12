"""医保平台 appKey 签名：HMAC-SHA256 over 时间戳 + nonce + body 摘要。"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from typing import Any


def body_digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def sign_headers(
    app_key: str,
    app_secret: str,
    body: bytes,
    timestamp: str | None = None,
    nonce: str | None = None,
) -> dict[str, str]:
    if not app_key:
        raise ValueError("缺少 MI_SETTLEMENT_APP_KEY，无法生成签名")
    if not app_secret:
        raise ValueError("缺少 MI_SETTLEMENT_APP_SECRET，无法生成签名")
    stamp = timestamp or str(int(time.time()))
    random_nonce = nonce or secrets.token_hex(8)
    message = f"{stamp}.{random_nonce}.{body_digest(body)}"
    signature = hmac.new(app_secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()
    return {
        "X-App-Key": app_key,
        "X-Timestamp": stamp,
        "X-Nonce": random_nonce,
        "X-Signature": signature,
    }


def json_body(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


__all__ = ["body_digest", "json_body", "sign_headers"]
