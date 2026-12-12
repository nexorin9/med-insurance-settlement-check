"""列名别名表与冲突检测（M3）。

标准列名取 spec.md「最小数据格式与字段要求」全量字段；同一标准列被两个
原始列名命中、或一个原始列名映射到多个标准列，均显式报错而不猜测。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

FEE_FIELDS = [
    "床位费", "诊察费", "检查费", "化验费", "治疗费", "手术费", "护理费",
    "卫生材料费", "西药费", "中药饮片费", "中成药费", "一般诊疗费", "挂号费", "其他费",
]
PAYMENT_FIELDS = [
    "医保统筹基金支付", "补充医疗保险支付", "医疗救助支付",
    "个人负担", "其他支付", "个人支付",
]

CANONICAL_FIELDS = [
    "清单流水号", "结算期间", "统筹区", "病例唯一键", "住院医疗类型", "入院途径", "治疗类别",
    "入院时间", "出院时间", "主要诊断名称", "主要诊断代码", "其他诊断",
    "其他手术操作", "主要手术操作名称", "主要手术操作代码", "离院方式",
    "拟接收机构名称", "拟接收机构代码", "费用明细日期", "西药编码", "中医诊断代码",
    *FEE_FIELDS, "金额合计", *PAYMENT_FIELDS,
]

REQUIRED_FIELDS = [
    "清单流水号", "结算期间", "病例唯一键", "住院医疗类型", "入院途径", "治疗类别",
    "入院时间", "出院时间", "主要诊断名称", "主要诊断代码", "离院方式",
    "金额合计", *PAYMENT_FIELDS,
]

FIELD_TYPES: dict[str, str] = {
    "住院医疗类型": "int", "入院途径": "int", "治疗类别": "int", "离院方式": "int",
    "入院时间": "datetime", "出院时间": "datetime", "费用明细日期": "date",
    **{name: "decimal" for name in FEE_FIELDS},
    "金额合计": "decimal",
    **{name: "decimal" for name in PAYMENT_FIELDS},
}

_ALIASES: dict[str, tuple[str, ...]] = {
    "清单流水号": ("清单流水号", "结算清单流水号", "流水号", "清单编号", "settlement_no"),
    "结算期间": ("结算期间", "结算月份", "结算期", "账期", "period"),
    "统筹区": ("统筹区", "参保地统筹区", "医保统筹区", "region"),
    "病例唯一键": ("病例唯一键", "住院唯一号", "就诊号", "病例号", "masked_case_key"),
    "住院医疗类型": ("住院医疗类型", "医疗类型", "住院类型"),
    "入院途径": ("入院途径", "入院渠道", "入院方式"),
    "治疗类别": ("治疗类别", "治疗类型"),
    "入院时间": ("入院时间", "入院日期时间", "入院日期"),
    "出院时间": ("出院时间", "出院日期时间", "出院日期"),
    "主要诊断名称": ("主要诊断名称", "主诊断名称", "主要诊断"),
    "主要诊断代码": ("主要诊断代码", "主诊断代码", "主要诊断编码"),
    "其他诊断": ("其他诊断", "其他诊断名称", "其它诊断"),
    "其他手术操作": ("其他手术操作", "其他手术及操作", "其它手术操作"),
    "主要手术操作名称": ("主要手术操作名称", "主手术名称", "主要手术及操作名称"),
    "主要手术操作代码": ("主要手术操作代码", "主手术代码", "主要手术及操作编码"),
    "离院方式": ("离院方式", "出院方式"),
    "拟接收机构名称": ("拟接收机构名称", "转入机构名称", "接收机构名称"),
    "拟接收机构代码": ("拟接收机构代码", "转入机构代码", "接收机构编码"),
    "费用明细日期": ("费用明细日期", "费用发生日期", "费用日期"),
    "西药编码": ("西药编码", "西药医保编码"),
    "中医诊断代码": ("中医诊断代码", "中医病名代码"),
}
for _fee in FEE_FIELDS:
    _ALIASES[_fee] = (_fee, _fee.replace("费", "费用"), f"{_fee}金额")
for _pay in PAYMENT_FIELDS:
    _ALIASES[_pay] = (_pay, f"{_pay}金额")
_ALIASES["金额合计"] = ("金额合计", "总金额", "费用合计")

ALIASES: dict[str, tuple[str, ...]] = {k: tuple(v) for k, v in _ALIASES.items()}


class AliasConflictError(ValueError):
    """列名冲突；message 列出冲突的原始列名。"""


@dataclass
class HeaderMapping:
    raw_to_canonical: dict[str, str] = field(default_factory=dict)
    canonical_to_raw: dict[str, str] = field(default_factory=dict)
    unmatched: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "raw_to_canonical": dict(self.raw_to_canonical),
            "canonical_to_raw": dict(self.canonical_to_raw),
            "unmatched": list(self.unmatched),
        }


def _normalize(header: str) -> str:
    return re.sub(r"[\s_\-()（）]", "", str(header).lstrip("\ufeff")).lower()


def build_alias_index() -> dict[str, str]:
    index: dict[str, str] = {}
    for canonical, names in ALIASES.items():
        for name in names:
            key = _normalize(name)
            if key in index and index[key] != canonical:
                raise AliasConflictError(
                    f"原始列名 {name!r} 同时映射到 {index[key]!r} 与 {canonical!r}"
                )
            index[key] = canonical
    return index


ALIAS_INDEX: dict[str, str] = build_alias_index()


def normalize_headers(headers: list[str], extra_aliases: dict[str, str] | None = None) -> HeaderMapping:
    """把原始列名归一到标准列名，检测两类冲突并列出未命中列。"""
    index = dict(ALIAS_INDEX)
    for raw, canonical in (extra_aliases or {}).items():
        if canonical not in CANONICAL_FIELDS:
            raise AliasConflictError(f"自定义别名 {raw!r} 指向未知标准列 {canonical!r}")
        index[_normalize(raw)] = canonical

    mapping = HeaderMapping()
    canonical_hits: dict[str, list[str]] = {}
    for raw in headers:
        if raw is None or str(raw).strip() == "":
            continue
        key = _normalize(raw)
        canonical = index.get(key)
        if canonical is None:
            mapping.unmatched.append(str(raw))
            continue
        if canonical in canonical_hits:
            raise AliasConflictError(
                f"标准列 {canonical!r} 被多个原始列名命中：{canonical_hits[canonical] + [str(raw)]}"
            )
        canonical_hits[canonical] = [str(raw)]
        mapping.raw_to_canonical[str(raw)] = canonical
        mapping.canonical_to_raw[canonical] = str(raw)
    return mapping


def coverage_fields() -> list[str]:
    """规则完整性校验使用的字段全集。"""
    return list(CANONICAL_FIELDS)
