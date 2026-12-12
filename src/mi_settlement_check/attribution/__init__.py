"""归因模型网关与降级（M5）。"""

from .fallback import AttributionResult, attribute_with_fallback, rule_summary
from .gateway import GatewayResponse, ModelGateway
from .schema import (
    AttributionInput,
    AttributionOutput,
    build_prompt,
    parse_output,
    validate_output,
)

__all__ = [
    "AttributionInput", "AttributionOutput", "AttributionResult", "GatewayResponse",
    "ModelGateway", "attribute_with_fallback", "build_prompt", "parse_output",
    "rule_summary", "validate_output",
]
