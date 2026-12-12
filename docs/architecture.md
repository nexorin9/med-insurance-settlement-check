# 架构与关键不变量

## 主路径

```text
HIS 导出 CSV/XLSX（或可选 HIS GET）
        │  编码探测 utf-8-sig → gbk；列名别名归一；类型强转（显式失败）
        ▼
批次绑定（结算期 + 统筹区 + 文件哈希）→ 规则集编译（YAML + JSON Schema）
        │  逐行求值：七类算子 + And/Comparison/Nullity 条件分派
        ▼
violation 明细（rule_id / 行号 / 字段 / 现值 / basis / severity / 建议方向）
        │  归因网关（OpenAI-compatible，结构化再校验 + 降级，不自动采纳）
        ▼
人工逐条采纳 / 驳回 / 撤回 → fixed.csv + diff.md
        │  医保平台预检 → 上传（签名 + 幂等键）→ 回执查询
        ▼
SQLite 台账 + 只增不改审计链 + 本地产物目录
```

## 规则 DSL

| 类型 | 参数 | 参考机制 |
|---|---|---|
| `existence` | `fields` | 必填字段为空即产出 violation |
| `value_set` | `allowed` | 参考值域算子的 `unexpected_count` 全量计数 |
| `structure` | `pattern`、`length` | ICD-10 6 位、ICD-9-CM-3 6 位、西药 23 位 |
| `unique` | `field`、`forbidden_in` | 流水号唯一；其他诊断不得夹带主诊断 |
| `time_order` | `start_field`、`end_field`、`detail_field` | 入院 ≤ 出院，费用日期在窗内 |
| `linkage` | `when_field` / `when_values` / `require_fields` | 离院方式 2/3 → 拟接收机构必填 |
| `reconciliation` | `equation`、`tolerance` | 逐行多列求等，Decimal 两位精度 |

每条规则必带 `basis`（文号）与 `severity`（blocker / major / minor），
并标 `layer`（asset_verified / official_style）与 `coverage`（covered /
not_covered / dictionary_required）。编译期错误逐条列出 rule_id，不静默跳过。
`not_covered` 显示「本版未覆盖」，不计入通过；字典未装载显示「不可判定」。

## 批次状态机

```text
待导入 → 已导入 → 已校验 → 待确认 → 已确认 → 已生成修正清单
       → 已预检 → 已提交 → 已回执
                              └→ 被退回 → 已导入（可再编辑再提交）
```

非法迁移抛错并写审计事件；状态歧义（0 个或多个候选）返回 `None`，不猜。
确认动作只改本行确认状态，不推进批次状态。

## 审计链

`audit_events` 只增不改，无 update/delete 接口。字段：批次、规则集版本、
rule_id、行号、字段、旧值、新值、操作人、时间、model_call_id、detail。
`model_calls` 记 model_call_id / model / 耗时 / 是否降级 / 输入输出摘要，可按
rule_id + 行号反查。模型输出永不自动采纳；降级结果标「不可自动采纳」。

## 幂等与原子写

- 幂等键 = `sha256(批次 + 规则集版本 + 文件哈希)`；上传请求带 `Idempotency-Key`。
- 规则集版本、fixed.csv、diff.md、receipt.json 一律先写 `.tmp` 再 `os.replace`。
- 同批次同键重放：校验结果条数不变、审计校验事件只落一条、上传调用不增加。
- 金额运算全程 `Decimal`，两位小数比较，容差 0.01 元，不用 float 中转。

## 脱敏

产物只含行号、字段名、金额与掩码病例键；落盘前扫描「姓名 / 住院号 /
身份证号」及 18 位身份证模式，命中即中止写出。`audit --scan` 可回归扫描目录。
