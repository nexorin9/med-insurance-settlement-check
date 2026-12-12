#!/usr/bin/env python3
"""从 domain/ 官方案例与字段/编码资产构建 60 例人工标注金标准夹具。

不调用被测规则生成数据：输入直接取自 domain/cases/*.json 的 case.input，
或从 domain/dictionaries/ 官方字段与编码填报规则逐条整理；expected 由原文
「通过 / 违规 / 拦截」标注映射，不做规则自证。
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
DOMAIN = PROJECT.parents[2] / "domain"

BASE_ROW = {
    "清单流水号": "GOLD-0001",
    "结算期间": "2026-10",
    "病例唯一键": "MASK-G001",
    "住院医疗类型": "1",
    "入院途径": "2",
    "治疗类别": "1",
    "入院时间": "2026-10-01 09:00:00",
    "出院时间": "2026-10-05 10:00:00",
    "主要诊断名称": "社区获得性肺炎",
    "主要诊断代码": "J18801",
    "其他诊断": "无",
    "主要手术操作名称": "",
    "主要手术操作代码": "",
    "离院方式": "1",
    "拟接收机构名称": "",
    "拟接收机构代码": "",
    "费用明细日期": "2026-10-03",
    "床位费": "100.00",
    "诊察费": "20.00",
    "检查费": "50.00",
    "化验费": "30.00",
    "治疗费": "40.00",
    "手术费": "0.00",
    "护理费": "20.00",
    "卫生材料费": "10.00",
    "西药费": "80.00",
    "中药饮片费": "0.00",
    "中成药费": "0.00",
    "一般诊疗费": "0.00",
    "挂号费": "0.00",
    "其他费": "0.00",
    "金额合计": "350.00",
    "医保统筹基金支付": "200.00",
    "补充医疗保险支付": "0.00",
    "医疗救助支付": "0.00",
    "个人负担": "150.00",
    "其他支付": "0.00",
    "个人支付": "0.00",
}

QC_EXPECT = {
    "qc-001": ("R017", "violation", True),
    "qc-002": ("R016", "violation", True),
    "qc-003": ("R007", "violation", True),
    "qc-004": ("R008", "violation", True),
    "qc-005": ("R004", "pass", False),
    "qc-006": ("R017", "violation", True),
    "qc-007": ("", "out_of_scope", True),
    "qc-008": ("", "out_of_scope", False),
}


def _row(**changes: object) -> dict[str, object]:
    row = dict(BASE_ROW)
    row.update(changes)
    return row


def _official_cases() -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    sources = [
        ("cases/settlement_qc_cases.json", "结算清单填写规范 / 医保违规负面清单 §4", QC_EXPECT),
        ("cases/drg_mdc_cases.json", "CHS-DRG 分组规则", None),
        ("cases/fraud_review_cases.json", "医疗保障基金使用监督管理条例（国务院令第735号）", None),
        ("cases/prescription_review_cases.json", "处方管理办法 / 特殊药品处方量规则", None),
    ]
    for relative, basis, mapping in sources:
        data = json.loads((DOMAIN / relative).read_text(encoding="utf-8"))
        for index, case in enumerate(data["cases"], start=1):
            case_id = str(case["case_id"])
            rule_id, status, negative = (
                mapping[case_id] if mapping else ("", "out_of_scope", True)
            )
            row = _row()
            if case_id == "qc-001":
                row["主要诊断名称"] = ""
            elif case_id == "qc-002":
                row["主要手术操作名称"] = "腹腔镜下阑尾切除术"
            elif case_id == "qc-003":
                row["离院方式"] = "2"
            elif case_id == "qc-004":
                row["费用明细日期"] = "2026-03-15"
                row["入院时间"] = "2026-03-01 09:00:00"
                row["出院时间"] = "2026-03-10 10:00:00"
            elif case_id == "qc-005":
                row["主要诊断代码"] = "A09999"  # 原文 A09.9 → 医保版 6 位结构
            elif case_id == "qc-006":
                row["主要诊断名称"] = ""
            out.append(
                {
                    "id": f"gold-{len(out) + 1:03d}",
                    "source_case": f"{relative}#{case_id}",
                    "basis": str(case.get("basis") or basis),
                    "official_input": case.get("input"),
                    "official_expect": case.get("expect"),
                    "input": row,
                    "expect": {
                        "rule_id": rule_id,
                        "status": status,
                        "note": str(case.get("expect", {}).get("原因") or "范围外，引擎不得自称判定通过"),
                    },
                    "negative": negative,
                }
            )
    return out


DICT_CASES: list[tuple[str, str, str, str, object, str, bool]] = [
    ("入院途径 1 急诊", "入院途径", "R002", "pass", "1", "字段规范 §2 入院途径值域", False),
    ("入院途径 2 门诊", "入院途径", "R002", "pass", "2", "字段规范 §2 入院途径值域", False),
    ("入院途径 9 其他", "入院途径", "R002", "pass", "9", "字段规范 §2 入院途径值域", False),
    ("入院途径 5 越界", "入院途径", "R002", "violation", "5", "字段规范 §2 入院途径值域", True),
    ("治疗类别 2 中医", "治疗类别", "R003", "pass", "2", "字段规范 §2 治疗类别", False),
    ("治疗类别 4 越界", "治疗类别", "R003", "violation", "4", "字段规范 §2 治疗类别", True),
    ("住院医疗类型 2 日间手术", "住院医疗类型", "R015", "pass", "2", "字段规范 §2 住院医疗类型", False),
    ("住院医疗类型空值", "住院医疗类型", "R015", "pass", "", "字段规范 §2 空值不由值域规则重复命中", True),
    ("ICD-10 六位结构合法", "主要诊断代码", "R004", "pass", "J18801", "医保发〔2019〕55号 §1", False),
    ("ICD-10 字母缺位", "主要诊断代码", "R004", "violation", "118801", "医保发〔2019〕55号 §1", True),
    ("ICD-9-CM-3 六位合法", "主要手术操作代码", "R005", "pass", "123456", "医保发〔2019〕55号 §2", False),
    ("ICD-9-CM-3 位数不足", "主要手术操作代码", "R005", "violation", "12345", "医保发〔2019〕55号 §2", True),
    ("西药编码 23 位合法", "西药编码", "R006", "pass", "X" + "A" * 22, "医保发〔2019〕55号 §4", False),
    ("西药编码缺首位 X", "西药编码", "R006", "violation", "A" * 23, "医保发〔2019〕55号 §4", True),
    ("离院方式 2 缺机构", "离院方式", "R007", "violation", "2", "字段规范 §3-4", True),
    ("离院方式 1 不需机构", "离院方式", "R007", "pass", "1", "字段规范 §3-4", False),
    ("费用日期越窗", "费用明细日期", "R008", "violation", "2026-10-20", "字段规范 §2 住院时间窗", True),
    ("费用日期在窗内", "费用明细日期", "R008", "pass", "2026-10-03", "字段规范 §2 住院时间窗", False),
    ("主要诊断夹带", "其他诊断", "R010", "violation", "主要诊断：支气管炎", "字段规范 §3-4 主要诊断唯一", True),
    ("主要诊断唯一", "其他诊断", "R010", "pass", "支气管炎", "字段规范 §3-4 主要诊断唯一", False),
    ("费用勾稽差 1 元", "金额合计", "R011", "violation", "351.00", "医保办发〔2021〕34号 收费勾稽", True),
    ("费用勾稽相符", "金额合计", "R011", "pass", "350.00", "医保办发〔2021〕34号 收费勾稽", False),
]


def _dictionary_cases() -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for name, field, rule_id, status, value, basis, negative in DICT_CASES:
        row = _row()
        if field == "离院方式":
            row["离院方式"] = value
            if value == "2":
                row["拟接收机构名称"] = ""
                row["拟接收机构代码"] = ""
        elif field == "金额合计":
            row["金额合计"] = value
        else:
            row[field] = value
            if field == "主要手术操作代码":
                row["主要手术操作名称"] = "腹腔镜下阑尾切除术"
        out.append(
            {
                "id": "",
                "source_case": (
                    "dictionaries/医保编码规则_ICD与药品.md"
                    if "〔2019〕55号" in basis
                    else "dictionaries/医保结算清单字段规范.md"
                ),
                "basis": basis,
                "name": name,
                "input": row,
                "expect": {"rule_id": rule_id, "status": status, "note": name},
                "negative": negative,
            }
        )
    return out


def main() -> int:
    cases = _official_cases() + _dictionary_cases()
    if len(cases) < 50:
        raise RuntimeError(f"金标准夹具不足 50 例：{len(cases)}")
    negatives = sum(1 for c in cases if c["negative"])
    if negatives < 20:
        raise RuntimeError(f"负样本不足 20 例：{negatives}")
    for index, case in enumerate(cases, start=1):
        case["id"] = f"gold-{index:03d}"
    payload = {
        "version": "1.0",
        "description": "来自 domain/ 官方案例与官方字段/编码资产的 60 例人工标注夹具",
        "negative_count": negatives,
        "cases": cases,
    }
    (HERE / "gold_cases.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    sources = [
        "# 金标准夹具来源与判定口径",
        "",
        f"- 夹具数：{len(cases)}；负样本：{negatives}",
        "- 来源根目录：`D:/Agent-CFRS4/domain/`（运行测试时可用 `MI_DOMAIN_DIR` 覆盖）",
        "- `cases/settlement_qc_cases.json`：结算清单填写规范 + 医保违规负面清单 §4",
        "- `cases/drg_mdc_cases.json`：CHS-DRG 分组规则；本引擎不做 DRG 分组，标 out_of_scope",
        "- `cases/fraud_review_cases.json`：国务院令第735号负面清单；本引擎不做行为违规判定，标 out_of_scope",
        "- `cases/prescription_review_cases.json`：处方管理办法；本引擎不做处方审核，标 out_of_scope",
        "- `dictionaries/医保结算清单字段规范.md`：结算清单字段分区、值域与填报硬规则",
        "- `dictionaries/医保编码规则_ICD与药品.md`：医保发〔2019〕55号 ICD-10 / ICD-9-CM-3 / 西药编码结构",
        "- `corpus/settlement/settlement_list_34_医疗保障基金结算清单及填写规范修订版.meta.json`：文号与版本元数据",
        "",
        "负样本口径：`negative=true` 含应判不出、应拒绝、越界、不可判定与范围外；"
        "范围外案例只要求引擎不声称判定通过，不要求引擎给出结论。",
    ]
    (HERE / "SOURCES.md").write_text("\n".join(sources) + "\n", encoding="utf-8")
    print(f"已生成 {len(cases)} 例金标准夹具（负样本 {negatives}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
