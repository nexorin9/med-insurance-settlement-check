"""集中配置面：端点、凭据、超时与重试参数一律从环境变量读取。

约束（贯穿全项目）：

* 任何凭据（token / api_key / appSecret）都**没有**代码内默认值，
  缺失时抛 :class:`ConfigError` 并**指名环境变量**，让运维一眼定位；
* 非敏感参数（超时、重试次数）允许有默认值，值仍可由环境变量覆盖；
* 业务层只依赖本模块的 dataclass，不直接读 ``os.environ``，
  也不 import 任何厂商 SDK。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

__all__ = [
    "ConfigError",
    "ModelConfig",
    "MiSettlementConfig",
    "HisConfig",
    "load_model_config",
    "load_mi_settlement_config",
    "load_his_config",
]


class ConfigError(RuntimeError):
    """配置缺失或取值非法；错误文案必须指名具体的环境变量。"""


def _require(env: Mapping[str, str], name: str) -> str:
    """取必需变量；缺失或空白即报错并指名变量名。"""
    value = (env.get(name) or "").strip()
    if not value:
        raise ConfigError(
            f"缺少必需的环境变量 {name}；请在 .env 或系统环境中设置后重试。"
        )
    return value


def _optional(env: Mapping[str, str], name: str, default: str = "") -> str:
    value = (env.get(name) or "").strip()
    return value or default


def _int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(
            f"环境变量 {name} 取值非法：{raw!r}，应为整数。"
        ) from exc


def _float(env: Mapping[str, str], name: str, default: float) -> float:
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigError(
            f"环境变量 {name} 取值非法：{raw!r}，应为数字。"
        ) from exc


def _base_url(env: Mapping[str, str], name: str) -> str:
    value = _require(env, name)
    if not value.lower().startswith(("http://", "https://")):
        raise ConfigError(
            f"环境变量 {name} 取值非法：{value!r}，应以 http:// 或 https:// 开头。"
        )
    return value.rstrip("/")


@dataclass(frozen=True)
class ModelConfig:
    """归因模型端点（单一 OpenAI-compatible 协议）。"""

    base_url: str
    api_key: str
    model: str
    timeout: float
    max_retries: int
    temperature: float = 0.1
    max_tokens: int = 800

    @property
    def chat_completions_url(self) -> str:
        """模型调用端点：``{MODEL_BASE_URL}/chat/completions``。"""
        return f"{self.base_url}/chat/completions"


@dataclass(frozen=True)
class MiSettlementConfig:
    """医保平台端点与凭据（预检 / 上传 / 回执查询）。"""

    base_url: str
    app_key: str
    app_secret: str
    token: str
    timeout: float

    @property
    def precheck_url(self) -> str:
        return f"{self.base_url}/api/v1/settlement/precheck"

    @property
    def upload_url(self) -> str:
        return f"{self.base_url}/api/v1/settlement/upload"

    def receipt_url(self, batch_ref: str) -> str:
        return f"{self.base_url}/api/v1/settlement/receipts/{batch_ref}"


@dataclass(frozen=True)
class HisConfig:
    """HIS 直连（可选入站读；文件拖入始终是主路径）。"""

    base_url: str
    api_token: str
    timeout: float

    def claims_url(self, period: str) -> str:
        return f"{self.base_url}/api/v1/settlement/claims?period={period}"


def load_model_config(env: Mapping[str, str] | None = None) -> ModelConfig:
    """读取模型配置；缺 ``MODEL_BASE_URL`` 或 ``MODEL_API_KEY`` 即报错。"""
    env = os.environ if env is None else env
    return ModelConfig(
        base_url=_base_url(env, "MODEL_BASE_URL"),
        api_key=_require(env, "MODEL_API_KEY"),
        model=_require(env, "MODEL_MODEL"),
        timeout=_float(env, "MODEL_TIMEOUT", 30.0),
        max_retries=_int(env, "MODEL_MAX_RETRIES", 2),
        temperature=_float(env, "MODEL_TEMPERATURE", 0.1),
        max_tokens=_int(env, "MODEL_MAX_TOKENS", 800),
    )


def load_mi_settlement_config(env: Mapping[str, str] | None = None) -> MiSettlementConfig:
    """读取医保平台配置；缺端点或凭据即报错并指名变量名。"""
    env = os.environ if env is None else env
    return MiSettlementConfig(
        base_url=_base_url(env, "MI_SETTLEMENT_BASE_URL"),
        app_key=_require(env, "MI_SETTLEMENT_APP_KEY"),
        app_secret=_require(env, "MI_SETTLEMENT_APP_SECRET"),
        token=_require(env, "MI_SETTLEMENT_TOKEN"),
        timeout=_float(env, "MI_SETTLEMENT_TIMEOUT", 30.0),
    )


def load_his_config(env: Mapping[str, str] | None = None) -> HisConfig:
    """读取 HIS 直连配置；HIS 直连为可选入口，缺失时由调用方决定是否报错。"""
    env = os.environ if env is None else env
    return HisConfig(
        base_url=_base_url(env, "HIS_BASE_URL"),
        api_token=_require(env, "HIS_API_TOKEN"),
        timeout=_float(env, "HIS_TIMEOUT", 30.0),
    )
