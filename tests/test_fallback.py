"""超时 / 连接错误 / 5xx 的退避重试与规则摘要降级。"""

import httpx

from mi_settlement_check.attribution.fallback import attribute_with_fallback
from mi_settlement_check.attribution.gateway import ModelGateway
from mi_settlement_check.attribution.schema import AttributionInput
from mi_settlement_check.config import load_model_config
from mi_settlement_check.rules.model import Basis, Rule, RuleType, Severity

RULE = Rule(
    "R002", RuleType.VALUE_SET, "入院途径", Basis("测试文号〔2026〕1号"),
    Severity.MAJOR, params={"allowed": [1, 2, 3, 9]},
    candidate_corrections=["改为 2"],
)
PAYLOAD = AttributionInput("R002", "测试", "入院途径", "5", row_context={"row_number": 3})


def _gateway(handler: object) -> ModelGateway:
    config = load_model_config(
        {
            "MODEL_BASE_URL": "https://model.internal/v1",
            "MODEL_API_KEY": "k", "MODEL_MODEL": "m", "MODEL_MAX_RETRIES": "2",
        }
    )
    return ModelGateway(config, httpx.Client(transport=httpx.MockTransport(handler)))  # type: ignore[arg-type]


def test_retry_twice_then_downgrade() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(503, text="down")

    audits: list[dict[str, object]] = []
    result = attribute_with_fallback(
        PAYLOAD, _gateway(handler), RULE,
        backoff_base=0.0, sleep_fn=lambda _: None, audit_sink=audits.append,
    )
    assert calls["n"] == 3
    assert result.degraded and result.auto_adoptable is False
    assert "规则 R002" in result.metadata["summary"]
    assert audits and audits[-1]["model_call_id"]
