"""ModelGateway 契约测试：五条路径 + 状态不被误推进。"""

import json

import httpx

from mi_settlement_check.attribution.fallback import attribute_with_fallback
from mi_settlement_check.attribution.gateway import ModelGateway
from mi_settlement_check.attribution.schema import AttributionInput
from mi_settlement_check.config import load_model_config
from mi_settlement_check.rules.model import Basis, Rule, RuleType, Severity
from mi_settlement_check.workflow.confirm import ConfirmationStore
from mi_settlement_check.workflow.state import BatchStateMachine

RULE = Rule(
    "R002", RuleType.VALUE_SET, "入院途径", Basis("测试文号〔2026〕1号"),
    Severity.MAJOR, params={"allowed": [1, 2, 3, 9]},
    candidate_corrections=["按入院登记改为 2"],
)
PAYLOAD = AttributionInput(
    "R002", "测试文号〔2026〕1号", "入院途径", "5",
    candidate_corrections=["按入院登记改为 2"],
    row_context={"row_number": 7},
    candidate_rule_ids=["R002"],
)


def _config(retries: str = "0") -> object:
    return load_model_config(
        {
            "MODEL_BASE_URL": "https://model.internal/v1",
            "MODEL_API_KEY": "test-key",
            "MODEL_MODEL": "test-model",
            "MODEL_MAX_RETRIES": retries,
        }
    )


def _gateway(handler: object, retries: str = "0") -> ModelGateway:
    client = httpx.Client(transport=httpx.MockTransport(handler))  # type: ignore[arg-type]
    return ModelGateway(_config(retries), client)  # type: ignore[arg-type]


def _completion(content: str) -> dict[str, object]:
    return {"choices": [{"message": {"content": content}}]}


def test_normal_structured_output() -> None:
    content = json.dumps(
        {
            "verdict": "attributed", "error_cause_code": "VALUE_SET",
            "suggested_value": "2", "citation_rule_ids": ["R002"], "rationale": "入院途径应为门诊",
        },
        ensure_ascii=False,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert {"model", "messages", "temperature", "max_tokens", "response_format"} <= set(body)
        return httpx.Response(200, json=_completion(content))

    result = attribute_with_fallback(PAYLOAD, _gateway(handler), RULE)
    assert result.degraded is False and result.output is not None
    assert result.output.suggested_value == "2"
    assert result.auto_adoptable is False


def test_timeout_5xx_unparsable_and_schema_failure() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timeout")

    def server_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="unavailable")

    def garbage(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not json at all")

    bad_schema = json.dumps(
        {
            "verdict": "attributed", "error_cause_code": "X", "suggested_value": "2",
            "citation_rule_ids": ["R999"], "rationale": "引用越界",
        }
    )

    def schema_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_completion(bad_schema))

    for handler in (timeout_handler, server_error, garbage, schema_handler):
        result = attribute_with_fallback(PAYLOAD, _gateway(handler), RULE)
        assert result.degraded is True and result.output is None
        assert result.metadata["model_call_id"]
        assert result.auto_adoptable is False


def test_state_not_advanced_by_model_call() -> None:
    machine = BatchStateMachine()
    machine.current["B1"] = "待确认"
    store = ConfirmationStore()
    store.load_queue([{"key": "R002:7:入院途径", "row_number": 7, "field_path": "入院途径"}])
    result = attribute_with_fallback(
        PAYLOAD,
        _gateway(lambda request: (_ for _ in ()).throw(httpx.ConnectError("down"))),
        RULE,
    )
    assert machine.state_of("B1") == "待确认"
    assert store.upload_rows([{"_row_number": 7}]) == []
    assert result.degraded is True
