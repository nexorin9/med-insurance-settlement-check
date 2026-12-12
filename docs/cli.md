# CLI 参考（运维与批处理通道）

桌面窗口是主入口；CLI 只供信息科做无人值守跑批、排障与 CI 回归。
统一入口：`python -m mi_settlement_check.cli <子命令>`（安装包后也可 `python -m mi_settlement_check`）。

## 子命令速查

| 子命令 | 用途 | 关键参数 |
|---|---|---|
| `rules` | 列出规则集；`--check` 做完整性校验 | `--ruleset`、`--coverage`、`--check` |
| `validate` | 读入清单 → 逐行求值 → 产物 | `input`、`--ruleset`、`--out`、`--region`、`--batch-ref`、`--dictionaries-loaded`、`--strict` |
| `dictionaries` | 查询字典装载状态 | 无 |
| `confirm` | 逐条采纳 / 驳回 / 撤回 | `--batch-ref`、`--accept`、`--reject`、`--withdraw`、`--accept-all`、`--operator` |
| `precheck` | 医保平台预检 POST | `--batch-ref`、`--out` |
| `upload` | 医保平台上传 POST（签名 + 幂等 + 续跑） | `--batch-ref`、`--out` |
| `receipts` | 回执查询 GET 与三态归一 | `--batch-ref`、`--out` |
| `batch` | 一个目录下多清单批处理 | `input_dir`、`--ruleset`、`--out`、`--region` |
| `audit` | 产物目录脱敏扫描 | `--scan` |
| `doctor` | 依赖 / 配置 / 语料自检 | 无 |
| `compare` | 同批次换版对拍 | `input`、`--old`、`--new`、`--out` |

## 可复制命令

```bash
# 安装与样例
pip install -e ".[dev]"
python scripts/generate_sample_batch.py --out data/samples/settlement_2026-10.csv

# 规则清单与完整性校验
python -m mi_settlement_check.cli rules --ruleset rulesets/settlement_v1.yaml
python -m mi_settlement_check.cli rules --check

# 校验 + 逐条确认 + 产物
python -m mi_settlement_check.cli validate data/samples/settlement_2026-10.csv --out out
python -m mi_settlement_check.cli confirm --out out --batch-ref <批次号> --accept-all
python -m mi_settlement_check.cli audit --scan out

# 批处理与自检
python -m mi_settlement_check.cli batch data/samples --out out
python -m mi_settlement_check.cli doctor
```

## 日志与退出码

- 结构化日志为 JSON 行，含 `event`、`ts` 与事件字段；校验完成事件含 `batch_ref`、`per_rule_counts`、`elapsed_ms`。
- `0` 成功；`1` 配置 / 规则 / 平台错误（ stderr 一句话，无 traceback）；`2` 仅 `--strict` 下存在命中。
- 平台调用错误码映射见 `src/mi_settlement_check/adapters/errors.py`，CLI 与桌面界面共用。

## 断点续跑

`batch` 对同一目录重跑时按批次目录判断是否已有产物；`upload` 读取
`out/<batch_ref>/upload_progress.json`，只上传尚未成功的行，幂等键保持不变。
台账侧 `upload_progress` 表记录同样的进度，重复提交不产生二次受理。
