#!/usr/bin/env python3
"""生成 1000 行脱敏合成结算清单（固定种子、断网可重跑）。

产物只含掩码病例键与占位统筹区，不含姓名 / 住院号 / 身份证号字样；
异常行按固定行号植入，供案例回归与规模验收共用。
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from decimal import Decimal, localcontext
from pathlib import Path

FEE_FIELDS = [
    "床位费", "诊察费", "检查费", "化验费", "治疗费", "手术费", "护理费",
    "卫生材料费", "西药费", "中药饮片费", "中成药费", "一般诊疗费", "挂号费", "其他费",
]
PAYMENT_FIELDS = [
    "医保统筹基金支付", "补充医疗保险支付", "医疗救助支付",
    "个人负担", "其他支付", "个人支付",
]
HEADERS = [
    "清单流水号", "结算期间", "统筹区", "病例唯一键", "住院医疗类型", "入院途径",
    "治疗类别", "入院时间", "出院时间", "主要诊断名称", "主要诊断代码", "其他诊断",
    "其他手术操作", "主要手术操作名称", "主要手术操作代码", "离院方式",
    "拟接收机构名称", "拟接收机构代码", "费用明细日期", "西药编码", "中医诊断代码",
    *FEE_FIELDS, "金额合计", *PAYMENT_FIELDS,
]

# 固定植入的异常行（1-based 数据行号）：期望命中的规则见 expected_anomalies.json
ANOMALIES = {
    2: ["R002"],                       # 入院途径越界
    3: ["R004"],                       # ICD-10 结构错
    4: ["R007"],                       # 离院方式 3 缺拟接收机构
    5: ["R011"],                       # 费用之和不等于合计
    6: ["R012"],                       # 支付之和不等于合计
    7: ["R008"],                       # 费用日期越窗
    8: ["R015"],                       # 住院医疗类型越界
    9: ["R001"],                       # 清单流水号缺失
    10: ["R006"],                      # 西药编码位数错
    11: ["R009"],                      # 与第 12 行重复流水号（双方均挂起）
    12: ["R009"],
    13: ["R016"],                      # 手术名称有、代码空
    14: ["R010"],                      # 其他诊断夹带主要诊断标记
    15: ["R003"],                      # 治疗类别越界
}


def _q2(value: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = 60
        return value


def _money(value: Decimal) -> str:
    return format(_q2(value), "f")


def build_rows(count: int, seed: int) -> list[dict[str, str]]:
    rng = random.Random(seed)
    rows: list[dict[str, str]] = []
    for index in range(1, count + 1):
        fee_values = {field: Decimal(str(rng.randint(50, 900))) / 10 for field in FEE_FIELDS}
        if index == 16:
            fee_values["床位费"] = Decimal("123456789012345678901234567890.11")  # 超长金额字段
        total = sum(fee_values.values(), Decimal("0"))
        declared_total = total + (Decimal("1.00") if index == 5 else Decimal("0"))
        payments = {
            "医保统筹基金支付": _q2(total * Decimal("0.50")),
            "补充医疗保险支付": _q2(total * Decimal("0.10")),
            "医疗救助支付": _q2(total * Decimal("0.05")),
            "个人负担": _q2(total * Decimal("0.20")),
            "其他支付": _q2(total * Decimal("0.05")),
            "个人支付": Decimal("0.00"),
        }
        payments["个人支付"] = _q2(total - sum(payments.values(), Decimal("0")))
        if index == 6:
            payments["个人支付"] += Decimal("2.00")
        row = {
            "清单流水号": f"SET-202610-{index:05d}",
            "结算期间": "2026-10",
            "统筹区": "PLACEHOLDER-REGION",
            "病例唯一键": f"MASK-{index:06d}",
            "住院医疗类型": "1",
            "入院途径": "2",
            "治疗类别": "1",
            "入院时间": "2026-10-05 09:30:00",
            "出院时间": "2026-10-10 10:00:00",
            "主要诊断名称": "上呼吸道感染",
            "主要诊断代码": "J06001",
            "其他诊断": "无",
            "其他手术操作": "无",
            "主要手术操作名称": "",
            "主要手术操作代码": "",
            "离院方式": "1",
            "拟接收机构名称": "",
            "拟接收机构代码": "",
            "费用明细日期": "2026-10-07",
            "西药编码": "X" + "A" * 22,
            "中医诊断代码": "",
            **{f: _money(v) for f, v in fee_values.items()},
            "金额合计": _money(declared_total),
            **{f: _money(v) for f, v in payments.items()},
        }
        if index in ANOMALIES:
            for rule_id in ANOMALIES[index]:
                if rule_id == "R002":
                    row["入院途径"] = "5"
                elif rule_id == "R004":
                    row["主要诊断代码"] = "ABC"
                elif rule_id == "R007":
                    row["离院方式"] = "3"
                elif rule_id == "R001":
                    row["清单流水号"] = ""
                elif rule_id == "R006":
                    row["西药编码"] = "XSHORT"
                elif rule_id == "R009":
                    row["清单流水号"] = "DUP-ROW"
                elif rule_id == "R016":
                    row["主要手术操作名称"] = "扁桃体切除术"
                elif rule_id == "R010":
                    row["其他诊断"] = "主要诊断：支气管炎"
                elif rule_id == "R015":
                    row["住院医疗类型"] = "9"
                elif rule_id == "R003":
                    row["治疗类别"] = "8"
                elif rule_id == "R008":
                    row["费用明细日期"] = "2026-10-20"
        rows.append(row)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 1000 行脱敏合成结算清单")
    parser.add_argument("--out", default="data/samples/settlement_2026-10.csv")
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=202610)
    args = parser.parse_args()
    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    rows = build_rows(args.count, args.seed)
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(rows)
    meta = target.with_name("expected_anomalies.json")
    meta.write_text(
        json.dumps(
            {
                "source": str(target.name),
                "seed": args.seed,
                "row_count": args.count,
                "anomalies": {str(k): v for k, v in ANOMALIES.items()},
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"已生成 {len(rows)} 行脱敏样例：{target}")
    print(f"植入异常 {len(ANOMALIES)} 组，期望清单：{meta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
