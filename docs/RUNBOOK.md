# RUNBOOK · 一条命令跑通输入到产物

> 本节回显采集于 Windows 11 · Python 3.13 · 2026-12-11，均为本轮真实运行结果。
> 完整日志：`../logs/task3-validate.log`、`../logs/task26-confirm.log`、
> `../logs/task15-rules-check.log`、`../logs/task27-audit.log`、`../logs/task43-doctor.log`。

## 唯一入口与默认参数

```text
python -m mi_settlement_check.cli validate <清单文件> [--ruleset rulesets/settlement_v1.yaml] [--out out] [--region *]
```

- `input`：CSV / XLSX，UTF-8(-SIG) 或 GBK；列名按别名表归一。
- `--ruleset`：默认 `rulesets/settlement_v1.yaml`；`--out`：默认项目根 `out/`。
- `--region`：统筹区，默认 `*`；`--batch-ref`：可指定批次号，缺省由结算期 + 统筹区 + 文件哈希生成。
- `--dictionaries-loaded`：显式声明字典已装载；未装载时相关规则标不可判定。
- `--strict`：有命中时退出码 2（默认 0，便于先拿到产物）。

## 真实运行 1：样例生成 → 校验

```bash
python scripts/generate_sample_batch.py --out data/samples/settlement_2026-10.csv
python -m mi_settlement_check.cli validate data/samples/settlement_2026-10.csv --out out
```

真实回显（完整一行）：

```text
{"batch_ref": "2026-10-ALL-bab0cab4", "diff": "out\\2026-10-ALL-bab0cab4\\diff.md", "elapsed_ms": 273.266, "event": "validate_done", "indeterminate_count": 1996, "per_rule_counts": {"R001": 1, "R002": 1, "R003": 1, "R004": 1, "R006": 1, "R007": 2, "R008": 1, "R010": 1, "R011": 1, "R012": 2, "R015": 1, "R016": 1}, "ruleset_version": "v1.0", "total_rows": 1000, "ts": "2026-12-11T10:09:10", "violation_count": 14}
```

退出码 `0`。产物目录 `out/2026-10-ALL-bab0cab4/`：`diff.md`、`fixed.csv`（确认后生成）、
`summary.json`、`queue.json`、`batch.json`、`baseline_compare.json`、`scale_metrics.json`、
`headers.json`、`rows.json`。

## 真实运行 2：逐条确认 → 修正清单

```bash
python -m mi_settlement_check.cli confirm --out out --batch-ref 2026-10-ALL-bab0cab4 --accept-all
```

真实回显：

```text
{"accepted": 14, "batch_ref": "2026-10-ALL-bab0cab4", "event": "confirm_done", "item": "", "pending": 0, "rejected": 0, "ts": "2026-12-11T10:09:16"}
```

`fixed.csv` 共 13 行（表头 + 12 个不重复已确认行），列顺序与源文件一致。

## 真实运行 3：规则校验 / 脱敏扫描 / 环境自检

```text
{"coverage_report": "...\\rulesets\\coverage_report.json", "event": "rules_check_passed", "rule_count": 17, "ts": "2026-12-11T10:11:00"}
{"event": "audit_scan_passed", "path": "out", "state_machine": ["待导入", "已导入", "已校验", "待确认", "已确认", "已生成修正清单", "已预检", "已提交", "已回执"], "ts": "2026-12-11T10:11:01"}
```

`doctor` 对依赖 PASS、对规则集 PASS；未设置医保平台 / 模型环境变量时逐项 WARN
并给出 `按 .env.example 设置 <变量名> 后重试`，不把缺失凭据当作失败。

## 产物字段与核对方法

| 文件 | 字段 | 如何核对 |
|---|---|---|
| `diff.md` | 行号 / 字段 / 现值 / rule_id / basis / 严重度 / 建议方向 | `grep -c '^| ' diff.md` 与回显 `violation_count` 对照（样本封顶每规则 20） |
| `summary.json` | total_rows / total_violations / sampled_violations / per_rule_counts | 与日志逐字段对照 |
| `baseline_compare.json` | baseline_violations / full_violations / delta / per_rule_contribution | `delta = full - baseline`，贡献度之和 = delta |
| `scale_metrics.json` | total_elapsed_ms / p95_latency_ms / cap_consistency | 1000 行 ≤ 60s、P95 ≤ 50ms、一致性 true |
| `fixed.csv` | 与源文件同列序 | 行数 = 已确认行数；金额两位小数 |

一条命令抽查证据行：

```bash
grep -n 'R011\|医保办发' out/2026-10-ALL-bab0cab4/diff.md | head -5
```

## doctor 自检项

- 依赖：`httpx` / `openpyxl` / `pytest` 是否可导入，缺失给 `pip install <包名>`。
- 配置：`MODEL_BASE_URL` / `MODEL_API_KEY` / `MI_SETTLEMENT_BASE_URL` / `MI_SETTLEMENT_TOKEN` 是否设置（不回显值）。
- 语料：`rulesets/settlement_v1.yaml` 是否存在，缺失提示从发布包恢复。
