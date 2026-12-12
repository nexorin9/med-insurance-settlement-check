"""正式对接层（M7）：医保平台、HIS 直连、签名与错误码。"""

from .errors import classify_status, error_payload, user_message
from .his_client import HisClient, HisFetchError
from .mi_platform import (
    MiPlatformClient,
    PlatformError,
    PrecheckBlockedError,
    make_idempotency_key,
)
from .signing import sign_headers

__all__ = [
    "MiPlatformClient", "PlatformError", "PrecheckBlockedError", "make_idempotency_key",
    "HisClient", "HisFetchError", "sign_headers", "classify_status", "error_payload", "user_message",
]
