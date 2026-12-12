"""单一 OpenAI-compatible ModelGateway（M5）。

业务层只调用 attribute()，不 import 任何厂商 SDK；端点、凭据、model、
timeout、max_retries、temperature、max_tokens 全部来自配置面。
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx

from ..config import ModelConfig, load_model_config
from .schema import AttributionInput, build_prompt


@dataclass
class GatewayResponse:
    raw_text: str
    metadata: dict[str, Any]


class ModelGateway:
    """唯一模型网关；默认启动路径只指向环境变量配置的服务端。"""

    def __init__(self, config: ModelConfig | None = None, client: httpx.Client | None = None):
        self.config = config or load_model_config()
        self._client = client
        self._owns_client = client is None

    def _request_body(self, prompt: str) -> dict[str, Any]:
        return {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": "只输出结构化 JSON，不输出解释性前后缀。"},
                {"role": "user", "content": prompt},
            ],
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "response_format": {"type": "json_object"},
        }

    def attribute(self, payload: AttributionInput) -> GatewayResponse:
        started = time.perf_counter()
        call_id = f"model-{uuid.uuid4().hex[:12]}"
        client = self._client or httpx.Client(timeout=self.config.timeout)
        try:
            response = client.post(
                self.config.chat_completions_url,
                headers={
                    "Authorization": f"Bearer {self.config.api_key}",
                    "Content-Type": "application/json",
                },
                json=self._request_body(build_prompt(payload)),
            )
            response.raise_for_status()
            data = response.json()
            raw_text = data["choices"][0]["message"]["content"]
            if not isinstance(raw_text, str):
                raise ValueError("模型响应 choices[0].message.content 不是字符串")
        finally:
            if self._owns_client:
                client.close()
        return GatewayResponse(
            raw_text=raw_text,
            metadata={
                "model_call_id": call_id,
                "model": self.config.model,
                "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
                "degraded": False,
                "input_summary": f"{payload.rule_id}:{payload.field_path}",
                "output_summary": raw_text[:200],
                "rule_id": payload.rule_id,
                "row_number": int(payload.row_context.get("row_number", 0)),
            },
        )

    def close(self) -> None:
        if self._owns_client:
            # attribute() 已按调用关闭；保留接口供外部统一释放
            return


__all__ = ["GatewayResponse", "ModelGateway"]
