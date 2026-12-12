"""规则集编译器：YAML → JSON Schema 校验 → 类型归一 → 可执行规则。

本环境可能没有 PyYAML / jsonschema；编译器提供同语义的最小解析器与校验器，
有依赖时优先使用官方库。无论哪条路径，编译错误都逐条指出 rule_id，绝不静默跳过。
参考：great_expectations/expectations/core/expect_column_distinct_values_to_be_in_set.py
的 ``_validate``：unexpected_count 为全量命中数、partial_unexpected_list 为封顶样本。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .model import Basis, Coverage, Layer, Rule, RuleSet, RuleType, Severity

try:  # 可选依赖：有则使用官方实现
    import yaml as _yaml
except ImportError:  # pragma: no cover - 环境相关
    _yaml = None

try:
    import jsonschema as _jsonschema
except ImportError:  # pragma: no cover - 环境相关
    _jsonschema = None


class CompileError(ValueError):
    """规则集编译失败；message 汇总了所有错误。"""

    def __init__(self, errors: list[dict[str, str]]):
        self.errors = errors
        detail = "\n".join(
            f"[{e.get('rule_id', '<ruleset>')}] {e['reason']}" for e in errors
        )
        super().__init__(f"规则集编译失败（{len(errors)} 项）：\n{detail}")


# --------------------------------------------------------------------------- #
# 最小 YAML 子集解析器：mapping / sequence / 标量 / 行内 list / 行内 map
# --------------------------------------------------------------------------- #
def _strip_comment(line: str) -> str:
    quote = ""
    for i, ch in enumerate(line):
        if ch in "'\"" and (i == 0 or line[i - 1] != "\\"):
            quote = "" if quote == ch else (quote or ch)
        elif ch == "#" and not quote and (i == 0 or line[i - 1].isspace()):
            return line[:i].rstrip()
    return line.rstrip()


def _split_kv(text: str) -> tuple[str, str]:
    quote = ""
    depth = 0
    for i, ch in enumerate(text):
        if ch in "'\"" and (i == 0 or text[i - 1] != "\\"):
            quote = "" if quote == ch else (quote or ch)
        elif not quote:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
            elif ch == ":" and depth == 0 and (i + 1 == len(text) or text[i + 1].isspace()):
                return text[:i].strip(), text[i + 1 :].strip()
    raise ValueError(f"无法解析 YAML 键值行：{text!r}")


def _split_inline(text: str) -> list[str]:
    out: list[str] = []
    quote = ""
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch in "'\"" and (not buf or buf[-1] != "\\"):
            quote = "" if quote == ch else (quote or ch)
            buf.append(ch)
        elif not quote and ch in "[{":
            depth += 1
            buf.append(ch)
        elif not quote and ch in "]}":
            depth -= 1
            buf.append(ch)
        elif ch == "," and not quote and depth == 0:
            out.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if "".join(buf).strip():
        out.append("".join(buf).strip())
    return out


def _scalar(text: str) -> Any:
    text = text.strip()
    if not text:
        return ""
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        inner = text[1:-1]
        return inner.replace("''", "'") if text[0] == "'" else inner.replace('\\"', '"')
    if text.startswith("[") and text.endswith("]"):
        return [_scalar(p) for p in _split_inline(text[1:-1])]
    if text.startswith("{") and text.endswith("}"):
        result: dict[str, Any] = {}
        for part in _split_inline(text[1:-1]):
            key, value = _split_kv(part)
            result[_scalar(key)] = _scalar(value)
        return result
    if text in ("null", "Null", "NULL", "~"):
        return None
    if text.lower() in ("true", "false"):
        return text.lower() == "true"
    if re.fullmatch(r"[+-]?\d+", text):
        return int(text)
    if re.fullmatch(r"[+-]?\d+\.\d+", text):
        return float(text)
    return text


def _minimal_yaml_load(text: str) -> dict[str, Any]:
    lines: list[tuple[int, str]] = []
    for raw in text.splitlines():
        line = _strip_comment(raw)
        if not line.strip() or line.lstrip().startswith("---"):
            continue
        lines.append((len(line) - len(line.lstrip(" ")), line.strip()))

    def parse_block(index: int, indent: int) -> tuple[Any, int]:
        if index >= len(lines):
            return None, index
        if lines[index][1].startswith("- "):
            items: list[Any] = []
            while index < len(lines) and lines[index][0] == indent and lines[index][1].startswith("- "):
                body = lines[index][1][2:].strip()
                index += 1
                if body and ":" in body and not body.startswith(("{", "[")):
                    key, value = _split_kv(body)
                    item: dict[str, Any] = {key: _scalar(value) if value else None}
                    if index < len(lines) and lines[index][0] > indent:
                        sub, index = parse_block(index, lines[index][0])
                        if isinstance(sub, dict):
                            item.update(sub)
                    items.append(item)
                else:
                    items.append(_scalar(body))
            return items, index
        mapping: dict[str, Any] = {}
        while index < len(lines) and lines[index][0] == indent and not lines[index][1].startswith("- "):
            key, value = _split_kv(lines[index][1])
            index += 1
            if value:
                mapping[key] = _scalar(value)
            elif index < len(lines) and lines[index][0] > indent:
                sub, index = parse_block(index, lines[index][0])
                mapping[key] = sub
            else:
                mapping[key] = None
        return mapping, index

    if not lines:
        return {}
    root, _ = parse_block(0, lines[0][0])
    if not isinstance(root, dict):
        raise ValueError("规则集根节点必须是映射")
    return root


def load_ruleset_document(path: str | Path) -> dict[str, Any]:
    text = Path(path).read_text(encoding="utf-8")
    if _yaml is not None:
        data = _yaml.safe_load(text)
    else:
        data = _minimal_yaml_load(text)
    if not isinstance(data, dict):
        raise ValueError("规则集根节点必须是映射")
    return data


def validate_schema(document: dict[str, Any], schema_path: str | Path | None = None) -> list[str]:
    """JSON Schema 校验；库缺失时按 schema 的核心约束做等价校验。"""
    if _jsonschema is not None and schema_path is not None and Path(schema_path).exists():
        schema = json.loads(Path(schema_path).read_text(encoding="utf-8"))
        validator = _jsonschema.Draft202012Validator(schema)
        return [f"{'.'.join(map(str, e.path))}: {e.message}" for e in validator.iter_errors(document)]
    errors: list[str] = []
    for key in ("version", "rules"):
        if key not in document:
            errors.append(f"缺少顶层字段 {key}")
    rules = document.get("rules")
    if not isinstance(rules, list) or not rules:
        errors.append("rules 必须是非空数组")
        return errors
    required = ("id", "type", "field_path", "basis", "severity")
    types = set(RuleType)
    severities = set(Severity)
    for i, rule in enumerate(rules):
        if not isinstance(rule, dict):
            errors.append(f"rules[{i}] 必须是映射")
            continue
        for key in required:
            if not rule.get(key):
                errors.append(f"rules[{i}].{key}: 必填")
        if rule.get("type") and rule["type"] not in {t.value for t in types}:
            errors.append(f"rules[{i}].type: 未知类型 {rule['type']}")
        if rule.get("severity") and rule["severity"] not in {s.value for s in severities}:
            errors.append(f"rules[{i}].severity: 未知严重度 {rule['severity']}")
        if not isinstance(rule.get("params", {}), dict):
            errors.append(f"rules[{i}].params: 必须是映射")
    return errors


def compile_ruleset(
    path: str | Path,
    schema_path: str | Path | None = None,
    strict: bool = True,
) -> RuleSet:
    """编译规则集。strict=True 时存在任何错误即抛 :class:`CompileError`。"""
    p = Path(path)
    document = load_ruleset_document(p)
    schema = schema_path or p.parent / "settlement_schema.json"
    errors: list[dict[str, str]] = []
    for message in validate_schema(document, schema):
        match = re.match(r"rules\[(\d+)\]", message)
        rid = ""
        if match:
            candidate = document.get("rules", [])
            if isinstance(candidate, list) and int(match.group(1)) < len(candidate):
                rid = str(candidate[int(match.group(1))].get("id") or "")
        errors.append({"rule_id": rid, "reason": message})

    seen: set[str] = set()
    compiled: list[Rule] = []
    for index, raw in enumerate(document.get("rules", [])):
        rid = str(raw.get("id") or f"rules[{index}]")
        if not isinstance(raw, dict):
            continue
        if rid in seen:
            errors.append({"rule_id": rid, "reason": "rule_id 重复"})
            continue
        seen.add(rid)
        try:
            basis_raw = raw.get("basis")
            if isinstance(basis_raw, dict):
                basis = Basis(
                    document=str(basis_raw.get("document") or ""),
                    article=str(basis_raw.get("article") or ""),
                    source_path=str(basis_raw.get("source_path") or ""),
                )
            else:
                basis = Basis(document=str(basis_raw or ""))
            if not basis.document:
                errors.append({"rule_id": rid, "reason": "basis 文号缺失"})
                continue
            severity = Severity(str(raw.get("severity") or ""))
            rule_type = RuleType(str(raw.get("type") or ""))
            layer = Layer(str(raw.get("layer") or Layer.ASSET_VERIFIED.value))
            coverage = Coverage(str(raw.get("coverage") or Coverage.COVERED.value))
            compiled.append(
                Rule(
                    id=rid,
                    type=rule_type,
                    field_path=str(raw.get("field_path") or ""),
                    basis=basis,
                    severity=severity,
                    params=dict(raw.get("params") or {}),
                    condition=raw.get("condition"),
                    layer=layer,
                    coverage=coverage,
                    description=str(raw.get("description") or ""),
                    candidate_corrections=list(raw.get("candidate_corrections") or []),
                )
            )
        except ValueError as exc:
            errors.append({"rule_id": rid, "reason": str(exc)})

    ruleset = RuleSet(
        version=str(document.get("version") or ""),
        rules=compiled,
        region=str(document.get("region") or "*"),
        effective_period=str(document.get("effective_period") or ""),
        source_path=str(p),
        errors=errors,
    )
    if strict and errors:
        raise CompileError(errors)
    return ruleset
