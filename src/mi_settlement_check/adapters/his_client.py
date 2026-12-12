"""HIS 直连（可选入站读）：失败显式报错并提示改用文件拖入。"""

from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

from ..config import HisConfig, load_his_config
from . import errors

PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class HisFetchError(RuntimeError):
    def __init__(self, code: str, detail: str = ""):
        self.code = code
        super().__init__(errors.user_message(code, detail))


@dataclass
class HisClient:
    config: HisConfig | None = None
    client: httpx.Client | None = None

    def __post_init__(self) -> None:
        self.config = self.config or load_his_config()
        self._owns_client = self.client is None
        self.client = self.client or httpx.Client(timeout=self.config.timeout)

    def close(self) -> None:
        if self._owns_client and self.client is not None:
            self.client.close()

    def fetch_claims(self, period: str) -> list[dict[str, object]]:
        """GET /api/v1/settlement/claims?period=yyyy-mm；不合法 period 不发请求。"""
        if not PERIOD_RE.fullmatch(period or ""):
            raise HisFetchError("BAD_REQUEST", f"结算期间 {period!r} 不是 yyyy-mm")
        assert self.config is not None and self.client is not None
        try:
            response = self.client.get(
                self.config.claims_url(period),
                headers={"Authorization": f"Bearer {self.config.api_token}"},
            )
        except httpx.TimeoutException as exc:
            raise HisFetchError("TIMEOUT", str(exc)) from exc
        except httpx.NetworkError as exc:
            raise HisFetchError("NETWORK", str(exc)) from exc
        if response.status_code >= 400:
            code = errors.classify_status(response.status_code)
            raise HisFetchError("HIS_FETCH_FAILED", f"HTTP {response.status_code}；请改用文件拖入")
        try:
            data = response.json()
        except ValueError as exc:
            raise HisFetchError("HIS_FETCH_FAILED", "上游响应不是 JSON；请改用文件拖入") from exc
        rows = data.get("claims") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            raise HisFetchError("HIS_FETCH_FAILED", "上游未返回 claims 数组；请改用文件拖入")
        return rows


__all__ = ["HisClient", "HisFetchError", "PERIOD_RE"]
