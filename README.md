# 医保结算清单合规校验

> 把 HIS 导出的本月医保结算清单拖进窗口点一次校验，当场拿到逐行写明「哪一行哪一栏违反哪条口径」的差异说明与修正后的可提交清单，点「预检」再「提交」拿到受理回执号。

医保办结算专员每月要把 HIS 导出的医保结算清单报到医保平台。清单里哪一行哪一栏不合规，从前靠人工翻表找行号、人工改表、人工写差异说明、人工重传。口径换版之后更要从头再核一遍。

本工具把这串动作收成一条闭环：拖入清单 → 逐行校验 → 看差异说明 → 逐条采纳或驳回 → 生成可提交清单 → 预检 → 提交 → 拿回执号。规则命中哪条口径、出自哪份文件文号、这一格该改成什么，都写在界面上，人只需要逐条点确认。

---

## 适用场景 / 目标岗位

| 岗位 | 什么时候用 | 得到什么 |
|------|------------|----------|
| 医保办结算专员 | 月度结算清单提交医保平台前 | 逐行写明「哪一行哪一栏违反哪条口径」的差异说明，以及修正后的可提交清单文件 |
| 医保办结算专员 | 清单被退回、需要重提 | 退回原因对应到具体行位与建议改值，不用整表重翻 |
| 医保办政策岗 | 省级或统筹区口径换版后 | 新旧两版口径对同一批次各跑一遍的结论对照，看哪些行的判定翻转了 |
| 信息科接口岗 | 对接医保平台网关、做无人值守跑批 | 预检、上传、回执查询的正式接口实现与凭据位置说明 |

---

## 能力要点

- **一眼定位到行与栏**：不合规的行按严重度排在中间栏，每条给出行号、字段名、当前值、命中的口径条款文号，不用在几千行里翻。
- **给得出「该改成什么」**：规则负责判「不合法」，归因环节负责说清「哪一种填报口径错了、建议改值是什么」；模型建议永不自动采纳。
- **只提交你确认过的行**：逐条采纳、驳回、撤回；没确认的行不进上传包，采纳之后还能撤回并留痕。
- **金额勾稽当场复算**：14 类费用之和与金额合计、各类支付之和与金额合计，用十进制精确复算，差多少报多少，不做浮点近似。
- **换版不覆盖旧结论**：同一批次用两版规则各跑一遍，产出「结论翻转条目清单」，旧结果仍然可查可回看。
- **产物不带患者身份信息**：所有输出只含行号、字段名、金额与掩码病例键，落盘前先扫一遍敏感字样。

---

## 快速开始

### 依赖

- Python ≥ 3.10（推荐 3.11+）
- 桌面环境需 PySide6 支持的平台（Windows 10+ / macOS）
- 1000 行级批次在普通办公终端即可跑；产物按批次分目录存放

### 安装

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
export PYTHONPATH=src        # 免安装直接跑 CLI 时
```

### 配置

凭据与端点全部从环境变量读取，代码里没有默认值；缺哪个变量会在启动时指名报错。

```bash
cp .env.example .env          # 按院内实际填写，.env 已被忽略
```

| 配置组 | 变量 | 默认值 | 说明 |
|--------|------|--------|------|
| 模型 | `MODEL_BASE_URL` / `MODEL_API_KEY` / `MODEL_MODEL` | 无 | OpenAI-compatible 端点与凭据，缺任一即指名报错 |
| 模型 | `MODEL_TIMEOUT` / `MODEL_MAX_RETRIES` | `30` / `2` | 超时秒数与最多重试次数（重试总数 ≤ 2 次额外尝试） |
| 医保平台 | `MI_SETTLEMENT_BASE_URL` / `APP_KEY` / `APP_SECRET` / `TOKEN` | 无 | 预检 / 上传 / 回执的正式协议凭据 |
| HIS | `HIS_BASE_URL` / `HIS_API_TOKEN` | 无 | 可选直连入口；文件拖入始终是主路径 |
| 字典 | `MI_DICTIONARIES_LOADED` | 空 | 未装载时相关规则显示「不可判定」 |

### 构建与验证

```bash
python scripts/generate_sample_batch.py --out data/samples/settlement_2026-10.csv
python -m mi_settlement_check.cli validate data/samples/settlement_2026-10.csv --out out
python -m mi_settlement_check.cli confirm --out out --batch-ref <批次号> --accept-all
python -m mi_settlement_check.cli audit --scan out
python -m pytest -q
python -m mi_settlement_check.ui.app       # 或安装后执行 mi-settlement-check
```

### 主命令速查

```bash
python -m mi_settlement_check.cli rules --check                 # 规则集完整性校验
python -m mi_settlement_check.cli validate <清单> --out out     # 校验并落产物
python -m mi_settlement_check.cli confirm --batch-ref <批次> --accept-all
python -m mi_settlement_check.cli batch data/samples --out out  # 无人值守跑批
python -m mi_settlement_check.cli doctor                        # 依赖/配置/语料自检
```

---

## 命令 / API / 配置说明

### 关键配置项

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `default_ruleset` | `rulesets/settlement_v1.yaml` | 规则集路径，可在 `config.toml` 调整 |
| `out_dir` | `out` | 批次产物根目录，按批次号分目录 |
| `sample_cap` | `20` | 每规则异常样本封顶；全量计数不受影响 |
| `reconciliation_tolerance` | `0.01` | 勾稽容差（元），超差才判差异 |
| `--region` | `*` | 统筹区；批次键 = 结算期 + 统筹区 + 文件哈希 |

### CLI 子命令 / 接口端点

| 命令或路径 | 用途 | 关键参数 |
|------------|------|----------|
| `cli rules` | 列出 / 校验规则集 | `--check`、`--ruleset` |
| `cli validate` | 读清单并产出差异说明 | `input`、`--out`、`--batch-ref`、`--strict` |
| `cli confirm` | 采纳 / 驳回 / 撤回 | `--accept`、`--reject`、`--withdraw`、`--accept-all` |
| `cli batch` | 目录级批处理 | `input_dir`、`--out` |
| `cli audit` | 产物脱敏扫描 | `--scan` |
| `POST /api/v1/settlement/precheck` | 医保平台预检 | Bearer Token + appKey 签名 |
| `POST /api/v1/settlement/upload` | 上传修正清单 | 签名 + `Idempotency-Key` |
| `GET /api/v1/settlement/receipts/{batch_ref}` | 回执三态查询 | Bearer Token |

### 错误与降级

| 场景 | 表现 | 处理方式 |
|------|------|----------|
| 文件编码既非 UTF-8 也非 GBK | 指名文件路径并报错 | 另存为 UTF-8 后重新拖入 |
| 字段类型不符 | 结构化错误写明行号 / 字段 / 原值 | 修正源表对应单元格，不静默置空 |
| 字典未装载 / 字段本版未覆盖 | 显示「不可判定」/「本版未覆盖」 | 装载字典或等待官方样式资产；不计入通过 |
| 模型超时 / 5xx / 输出非法 | 指数退避重试后降级为规则摘要 | 该行保持待确认；不出站提交 |
| 预检未通过 | 整批阻断并保留上游原因 | 按 `precheck_result.json` 修正后重试 |
| 回执未知态 | 状态不推进 | 稍后重查，不猜测受理结果 |

### 对接现有系统

| 对端系统 | 方向 | 协议与端点 | 凭据来源 |
|----------|------|-----------|----------|
| 医保结算平台 | 写 + 读 | `POST /precheck`、`POST /upload`、`GET /receipts/{batch_ref}` | 环境变量，字段规范见 `docs/integration.md` |
| HIS（可选入口） | 读 | `GET /api/v1/settlement/claims?period=yyyy-mm` | 环境变量；失败提示改用文件拖入 |
| 本地台账 | 读 + 写 | SQLite：`batches` / `audit_events` / `model_calls` | 无网络凭据，按结算期归档 |

---

## 典型场景

### 场景 1：医保办结算专员 —— 月度清单提交前自查

1. 从 HIS 导出本月结算清单（CSV / XLSX）。
2. 打开桌面程序，把文件拖进窗口，点「导入清单并开始校验」。
3. 中间栏按严重度列出不合规行，右栏给出字段、当前值、命中条款与建议改值。
4. 逐条采纳或驳回；采纳可撤回，撤回需二次确认并留痕。
5. 生成 `fixed.csv` 与 `diff.md`，点「预检」再「提交」，状态栏出现受理回执号。

```bash
python -m mi_settlement_check.cli validate data/samples/settlement_2026-10.csv --out out
python -m mi_settlement_check.cli confirm --out out --batch-ref 2026-10-ALL-bab0cab4 --accept-all
python -m mi_settlement_check.cli precheck --out out --batch-ref 2026-10-ALL-bab0cab4
```

### 场景 2：医保办政策岗 —— 口径换版后看结论翻转

1. 拿到新一版规则集，确认版本号与生效统筹区。
2. 对同一批次用新旧两版各跑一遍，旧结果不被覆盖。
3. 查看 `version_diff.json`：哪些行旧版通过新版不通过、哪些行反向翻转。

```bash
python -m mi_settlement_check.cli compare data/samples/settlement_2026-10.csv \
  --old rulesets/settlement_v1.yaml --new path/to/settlement_v2.yaml --out out
```

### 场景 3：信息科接口岗 —— 无人值守跑批

1. 把一个目录下的多份清单交给批处理入口。
2. 拿到 `batch_summary.json`：各批次命中数、耗时、失败原因。
3. 中断后按批次目录续跑，不重复处理已完成批次。

```bash
python -m mi_settlement_check.cli batch data/samples --out out
python -m mi_settlement_check.cli audit --scan out
```

---

## 输出样例

### 差异说明（diff.md）

```text
- 批次：2026-10-ALL-bab0cab4 ｜ 规则集：v1.0
- 总行数：1000 ｜ 命中行数：12 ｜ 命中条数：14
| 行号 | 字段 | 现值 | 命中规则 | 条款出处 | 严重度 | 建议改值方向 |
| 4 | 主要诊断代码 | ABC | R004 | 医保发〔2019〕55号·ICD-10医保版6位编码 | 阻断 | 按医保 ICD-10 医保版填写 6 位诊断代码 |
| 6 | 金额合计 | 费用之和=659.70；合计=660.70；差额=1.00 | R011 | 医保办发〔2021〕34号 | 阻断 | 按费用明细重算金额合计 |
```

### 修正后的可提交清单（fixed.csv）

```text
清单流水号,结算期间,病例唯一键,入院途径,...
SET-202610-00002,2026-10,MASK-000002,2,...
```

### 受理回执（receipt.json）

```text
{"batch_ref": "2026-10-ALL-bab0cab4", "state": "accepted",
 "receipt_no": "R-202610-001", "accepted_at": "2026-10-31T09:15:00+08:00"}
```

---

## 概念 / 实测对照

### 视觉目标

`docs/concepts/视觉目标卡.md` 给出起始态（空态引导）、首个可用瞬间（校验完成数值条刷新）、成形态（逐条确认与托盘常驻）的版式、配色与可达性约束。本项目不生成概念图，避免用效果图冒充实测。

### 实测证据

![桌面主窗口：三栏布局与数值条](docs/screenshots/desktop-main-window.png)

![真实差异说明片段](docs/screenshots/diff-sample.png)

![真实修正清单头部](docs/screenshots/fixed-csv-sample.png)

![真实 CLI 校验回显](docs/screenshots/cli-validate-session.png)

> **诚实标注**：视觉目标卡是设计意图，不是截图；四张图片由本轮真实运行采集（离屏 Qt 窗口抓取、真实产物与真实终端回显）。窄屏抽屉与托盘动效在目标卡中有描述，截图只覆盖 1280 档主窗口与文本产物，不声称完全一致。

---

## 架构与数据流

```text
HIS 导出 CSV/XLSX ──► 编码探测/别名归一/类型强转 ──► 批次绑定（结算期+统筹区+哈希）
        │
        ▼
规则集 YAML ──► 编译校验 ──► 七类算子逐行求值 ──► violation 明细（行号+字段+条款）
        │                                              │
        │                                              ▼
        │                                    归因网关（结构化再校验/降级）
        │                                              │
        ▼                                              ▼
人工采纳/驳回/撤回 ──► fixed.csv + diff.md ──► 预检 ──► 上传 ──► 回执 ──► SQLite 台账
```

### 关键不变量

- 幂等键 = `sha256(批次 + 规则集版本 + 文件哈希)`；同键重放不产生二次受理。
- 写盘先临时文件再原子换位，中断不留半文件；金额用 `Decimal`，不做浮点近似。
- 状态只能经 9 态状态机合法迁移；非法迁移抛错并写审计事件。
- 未确认行不进上传包；模型输出永不自动采纳、永不自动提交、不推进状态。
- 封顶只截样本不截计数；不可判定与本版未覆盖均不计入通过数。

---

## 安全与合规边界

- 不出诊断或治疗建议，不代签、不自动提交；模型建议永远保持「待确认」。
- 产物只含行号、字段名、金额与掩码病例键；落盘前扫描敏感字样，命中即中止。
- 凭据只从环境变量读取，不写进代码、`config.toml` 或产物。
- 193 项逐项明细未收录处显示「本版未覆盖」，字典未装载显示「不可判定」。
- 未实连生产端点：协议与字段规范已落盘，契约测试只用本地替身；接入条件见 `docs/integration.md`。

---

## 验收与自检

| 验收项 | 命令 | 期望结果 |
|--------|------|----------|
| 规则集编译 | `python -m mi_settlement_check.cli rules --check` | `rules_check_passed`，17 条规则 |
| 主干端到端 | `python -m mi_settlement_check.cli validate data/samples/settlement_2026-10.csv --out out` | 退出码 0，`diff.md` 含命中行与条款文号 |
| 产物脱敏 | `python -m mi_settlement_check.cli audit --scan out` | `audit_scan_passed` |
| 金标准对拍 | `python -m pytest tests/test_gold.py -q` | 60 例全命中，负样本 46 例 |
| 全量回归 | `python -m pytest -q` | 全部通过（106 项） |

---

## 项目结构

```text
med-insurance-settlement-check/
├── README.md                # 产品说明（本文件）
├── pyproject.toml           # 依赖与包入口
├── config.toml              # 非敏感运行配置
├── .env.example             # 凭据位模板（全部留空）
├── LICENSE / qrcode.jpg     # 许可与关注二维码
├── rulesets/                # 规则集 YAML、JSON Schema、覆盖度报告
├── fixtures/gold/           # 60 例金标准夹具与来源说明
├── docs/
│   ├── concepts/            # 结构化视觉目标卡
│   ├── screenshots/         # 真实运行截图
│   ├── cli.md               # CLI 参考
│   ├── architecture.md      # 规则 DSL / 状态机 / 审计链
│   ├── integration.md       # 医保平台字段规范
│   └── RUNBOOK.md           # 真实命令回显与核对方法
├── scripts/                 # 样例生成 / 截图采集 / 可重复验证
├── src/mi_settlement_check/
│   ├── rules/               # 数据模型、编译器、七类算子、勾稽、版本存储
│   ├── ingest/              # 编码探测、别名归一、类型强转
│   ├── engine/              # 批次、条件分派、求值、聚合、基线对照
│   ├── attribution/         # 单一模型网关、结构化再校验、降级
│   ├── workflow/            # 状态机、确认回写、产物渲染与原子写
│   ├── adapters/            # 医保平台 / HIS 客户端、签名、错误码
│   ├── ledger/              # SQLite 台账、审计链、模型调用元数据
│   ├── ui/                  # 令牌、QSS 主题、托盘与三栏窗口
│   ├── pipeline.py / cli.py # 共用主路径与运维入口
│   └── config.py            # 环境变量配置面
└── tests/                   # 规则 / 协议 / UI / 回归测试与案例夹具
```

---

## License

MIT

---

## 关注我们

欢迎扫码关注公众号，获取项目更新与交流加群：

![关注我们](qrcode.jpg)