# 金标准夹具来源与判定口径

- 夹具数：60；负样本：46
- 来源根目录：`D:/Agent-CFRS4/domain/`（运行测试时可用 `MI_DOMAIN_DIR` 覆盖）
- `cases/settlement_qc_cases.json`：结算清单填写规范 + 医保违规负面清单 §4
- `cases/drg_mdc_cases.json`：CHS-DRG 分组规则；本引擎不做 DRG 分组，标 out_of_scope
- `cases/fraud_review_cases.json`：国务院令第735号负面清单；本引擎不做行为违规判定，标 out_of_scope
- `cases/prescription_review_cases.json`：处方管理办法；本引擎不做处方审核，标 out_of_scope
- `dictionaries/医保结算清单字段规范.md`：结算清单字段分区、值域与填报硬规则
- `dictionaries/医保编码规则_ICD与药品.md`：医保发〔2019〕55号 ICD-10 / ICD-9-CM-3 / 西药编码结构
- `corpus/settlement/settlement_list_34_医疗保障基金结算清单及填写规范修订版.meta.json`：文号与版本元数据

负样本口径：`negative=true` 含应判不出、应拒绝、越界、不可判定与范围外；范围外案例只要求引擎不声称判定通过，不要求引擎给出结论。
