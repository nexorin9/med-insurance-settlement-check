"""出站错误码 → 用户可读文案映射（CLI 与界面共用）。"""

from __future__ import annotations

from typing import Any

ERROR_MESSAGES: dict[str, str] = {
    "AUTH_FAILED": "医保平台鉴权失败：请核对 TOKEN / appKey / appSecret 后重试。",
    "PRECHECK_BLOCKED": "预检未通过，整批已阻断：请先按 precheck_result.json 修正后重试。",
    "IDEMPOTENCY_CONFLICT": "同一幂等键已提交过，请查询回执，不要重复上传。",
    "BAD_REQUEST": "请求字段不符合医保平台规范：请核对批次字段后重试。",
    "RATE_LIMIT": "医保平台限流：请稍后重试，不要连续提交。",
    "UPSTREAM_5XX": "医保平台服务暂不可用：保留本地产物，稍后可断点续跑。",
    "TIMEOUT": "请求超时：检查网络后可重试，已成功的行不会重复上传。",
    "NETWORK": "网络不可达：检查医保专网连接；必要时改用线下提交流程。",
    "RECEIPT_UNKNOWN": "上游未返回明确回执：状态不推进，请稍后重新查询。",
    "SCHEMA_INVALID": "规则集或字段规范不合法：修正规则集后再跑，不用重试掩盖。",
    "CONFIG_MISSING": "缺少必需环境变量：按 .env.example 补齐后重试。",
    "HIS_FETCH_FAILED": "HIS 直连失败：请改用文件拖入路径，不会用假清单冒充成功。",
}


def classify_status(status_code: int) -> str:
    if status_code in (401, 403):
        return "AUTH_FAILED"
    if status_code == 400 or status_code == 422:
        return "BAD_REQUEST"
    if status_code == 409:
        return "IDEMPOTENCY_CONFLICT"
    if status_code == 429:
        return "RATE_LIMIT"
    if status_code >= 500:
        return "UPSTREAM_5XX"
    return "BAD_REQUEST"


def user_message(code: str, detail: str = "") -> str:
    base = ERROR_MESSAGES.get(code, f"未识别错误 {code}：请查看日志后联系信息科。")
    return f"{base}（{detail}）" if detail else base


def error_payload(code: str, detail: str = "") -> dict[str, Any]:
    return {"code": code, "message": user_message(code, detail), "retryable": code in
            {"UPSTREAM_5XX", "TIMEOUT", "RATE_LIMIT", "NETWORK", "RECEIPT_UNKNOWN"}}


__all__ = ["ERROR_MESSAGES", "classify_status", "error_payload", "user_message"]
