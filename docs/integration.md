# 医保平台对接字段规范（正式接口）

所有端点由 `MI_SETTLEMENT_BASE_URL` 拼装，凭据只从环境变量读取；
测试替身仅存在于 `tests/`，产品启动路径不指向 localhost。

## 1. 预检 `POST /api/v1/settlement/precheck`

请求头：`Authorization: Bearer $MI_SETTLEMENT_TOKEN`、`Content-Type: application/json`、
appKey 签名头（`X-App-Key` / `X-Timestamp` / `X-Nonce` / `X-Signature`）。

| 字段 | 类型 | 含义 |
|---|---|---|
| `batch_ref` | str | 批次号 = 结算期 + 统筹区 + 文件哈希前 8 位 |
| `period` | str | 结算期间 `yyyy-mm` |
| `region` | str | 统筹区 |
| `ruleset_version` | str | 规则集版本 |
| `row_count` | int | 清单行数 |
| `file_hash` | str | 输入文件 sha256 |
| `idempotency_key` | str | 批次 + 版本 + 文件哈希的摘要 |
| `checked_at` | str | UTC ISO 时间 |

响应 `passed=false` 时整批阻断，上游原因保真写 `out/<batch_ref>/precheck_result.json`，
不发生上传调用。

## 2. 上传 `POST /api/v1/settlement/upload`

除预检头外，必须带 `Idempotency-Key`。请求体含 `batch_ref`、
`idempotency_key`、`file_sha256`、`file_b64`、`confirmed_rows`、`uploaded_at`。
`confirmed_rows` 只列已确认行；未确认行不进上传体。
中断后从 `out/<batch_ref>/upload_progress.json` 续跑，已成功行不重复上传。

签名算法：`HMAC-SHA256(app_secret, "{timestamp}.{nonce}.{sha256(body)}")`，
缺 `MI_SETTLEMENT_APP_KEY` 或 `MI_SETTLEMENT_APP_SECRET` 时指名报错。

## 3. 回执 `GET /api/v1/settlement/receipts/{batch_ref}`

三态归一：

| 状态 | 判定 | 后续动作 |
|---|---|---|
| `accepted` | 有受理号与时间 | 写 `receipt.json`，台账回写受理号，状态到已回执 |
| `returned` | 上游返回退回原因与行位 | 批次打回可编辑态，保留原因，可再编辑再提交 |
| `unknown` | 上游未返回 / 超时 | 不推进状态，稍后重查 |

## 4. HIS 直连（可选）

`GET {HIS_BASE_URL}/api/v1/settlement/claims?period=yyyy-mm`，
请求头 `Authorization: Bearer $HIS_API_TOKEN`。period 非法不发请求；
401 / 404 / 5xx / 超时均显式报错并提示改用文件拖入，不返回空清单冒充成功。

## 5. 错误码

见 `src/mi_settlement_check/adapters/errors.py`：`AUTH_FAILED`、
`PRECHECK_BLOCKED`、`IDEMPOTENCY_CONFLICT`、`BAD_REQUEST`、`RATE_LIMIT`、
`UPSTREAM_5XX`、`TIMEOUT`、`NETWORK`、`RECEIPT_UNKNOWN`、`HIS_FETCH_FAILED`。

**接入条件**：院内提供 `MI_SETTLEMENT_BASE_URL` / `APP_KEY` / `APP_SECRET` /
`TOKEN`、`MODEL_BASE_URL` / `MODEL_API_KEY` / `MODEL_MODEL`、可选
`HIS_BASE_URL` / `HIS_API_TOKEN`。当前环境未实连任何生产端点；协议与字段规范
已落盘，契约测试使用本地替身。
