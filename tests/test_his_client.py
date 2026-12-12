"""HIS 直连契约：period 校验与失败显式报错。"""

import httpx
import pytest

from mi_settlement_check.adapters.his_client import HisClient, HisFetchError
from mi_settlement_check.config import load_his_config

CONFIG = load_his_config({"HIS_BASE_URL": "https://his.internal", "HIS_API_TOKEN": "t"})


def test_valid_period_and_headers() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/settlement/claims"
        assert request.url.params["period"] == "2026-10"
        assert request.headers["Authorization"] == "Bearer t"
        return httpx.Response(200, json={"claims": [{"清单流水号": "S1"}]})

    client = HisClient(CONFIG, httpx.Client(transport=httpx.MockTransport(handler)))
    assert client.fetch_claims("2026-10")[0]["清单流水号"] == "S1"


@pytest.mark.parametrize("period", ["2026", "2026-13", "2026/10", ""])
def test_invalid_period_does_not_request(period: str) -> None:
    called = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        called["n"] += 1
        return httpx.Response(200, json={"claims": []})

    client = HisClient(CONFIG, httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(HisFetchError):
        client.fetch_claims(period)
    assert called["n"] == 0


@pytest.mark.parametrize("status", [401, 404, 503])
def test_failures_point_to_file_import(status: int) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, text="error")

    client = HisClient(CONFIG, httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(HisFetchError) as exc:
        client.fetch_claims("2026-10")
    assert "文件拖入" in str(exc.value)
