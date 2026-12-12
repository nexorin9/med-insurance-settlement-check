"""CSV / XLSX 读取与编码探测（M3）。

编码顺序 utf-8-sig → gbk；两者皆失败则显式报错并给出文件路径，不静默兜底。
脏行（全空、行尾逗号、多余分隔符、列数不符）被跳过并记录行号与原因。
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path

from .aliases import HeaderMapping


class DataReadError(ValueError):
    """读取或编码探测失败。"""


@dataclass
class TableData:
    headers: list[str]
    rows: list[dict[str, str]] = field(default_factory=list)
    skipped: list[dict[str, object]] = field(default_factory=list)
    source_path: str = ""
    encoding: str = ""
    row_count: int = 0


def detect_encoding(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "gbk"):
        try:
            raw.decode(encoding)
            return encoding
        except UnicodeDecodeError:
            continue
    raise DataReadError("文件编码既非 UTF-8 也非 GBK，无法可靠读取；请另存为 UTF-8 后重试")


def _decode(raw: bytes, path: Path) -> tuple[str, str]:
    encoding = detect_encoding(raw)
    try:
        return raw.decode(encoding), encoding
    except UnicodeDecodeError as exc:
        raise DataReadError(f"读取 {path} 失败（{encoding} 解码异常）：{exc}") from exc


def _delimiter(line: str) -> str:
    counts = {d: line.count(d) for d in (",", "\t", ";")}
    best = max(counts, key=lambda k: counts[k])
    return best if counts[best] > 0 else ","


def _row_reason(cells: list[str], expected: int) -> str | None:
    if not any(str(c).strip() for c in cells):
        return "全空行"
    if len(cells) > expected:
        return "多余分隔符/行尾逗号"
    if len(cells) < expected:
        return "列数不足"
    return None


def read_table(path: str | Path, mapping: HeaderMapping | None = None) -> TableData:
    """读取表格；mapping 为空时保留原始表头，供别名归一前检查。"""
    p = Path(path)
    if not p.exists():
        raise DataReadError(f"输入文件不存在：{p}")
    suffix = p.suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        return _read_xlsx(p, mapping)
    if suffix not in (".csv", ".tsv", ".txt"):
        raise DataReadError(f"不支持的文件类型 {suffix!r}：{p}")
    text, encoding = _decode(p.read_bytes(), p)
    delimiter = _delimiter(text.splitlines()[0] if text.splitlines() else "")
    lines = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    if not lines:
        raise DataReadError(f"输入文件为空：{p}")
    headers = [str(h) for h in lines[0]]
    expected = len(headers)
    table = TableData(headers=headers, source_path=str(p), encoding=encoding)
    for excel_row, cells in enumerate(lines[1:], start=2):
        reason = _row_reason([str(c) for c in cells], expected)
        if reason is not None:
            table.skipped.append({"row_number": excel_row, "reason": reason, "raw": cells[:5]})
            continue
        raw_values = [str(c) for c in cells[:expected]]
        if mapping is None:
            table.rows.append({header: value for header, value in zip(headers, raw_values)} | {"_row_number": excel_row})
        else:
            record: dict[str, str] = {"_row_number": str(excel_row)}
            for header, value in zip(headers, raw_values):
                canonical = mapping.raw_to_canonical.get(header)
                if canonical is not None:
                    record[canonical] = value
            table.rows.append(record)
    table.row_count = len(table.rows)
    return table


def _read_xlsx(path: Path, mapping: HeaderMapping | None) -> TableData:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - 环境相关
        raise DataReadError("读取 XLSX 需要 openpyxl；请先安装后重试") from exc
    workbook = load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.active
    values = [["" if c is None else str(c) for c in row] for row in sheet.iter_rows(values_only=True)]
    workbook.close()
    if not values:
        raise DataReadError(f"输入文件为空：{path}")
    headers = values[0]
    expected = len(headers)
    table = TableData(headers=headers, source_path=str(path), encoding="xlsx")
    for excel_row, cells in enumerate(values[1:], start=2):
        reason = _row_reason(cells, expected)
        if reason is not None:
            table.skipped.append({"row_number": excel_row, "reason": reason, "raw": cells[:5]})
            continue
        record: dict[str, str] = {"_row_number": str(excel_row)}
        for header, value in zip(headers, cells):
            canonical = mapping.raw_to_canonical.get(header) if mapping else header
            if canonical is not None:
                record[str(canonical)] = value
        table.rows.append(record)
    table.row_count = len(table.rows)
    return table
