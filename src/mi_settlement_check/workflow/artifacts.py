"""可提交产物生成：diff.md / fixed.csv / receipt.json（原子写 + 脱敏扫描）。"""

from __future__ import annotations

import csv
import json
import os
import re
from pathlib import Path
from typing import Any

from ..engine.results import EvaluationResult
from .render import render_diff

SENSITIVE_WORDS = ("姓名", "住院号", "身份证号")
ID_CARD_RE = re.compile(r"(?<![0-9])[1-9][0-9]{16}[0-9Xx](?![0-9])")


class SensitiveDataError(ValueError):
    """产物含敏感字样，已中止写出。"""


def scan_sensitive(text: str) -> list[str]:
    """返回命中的敏感词/模式；产物落盘前必须为空。"""
    hits = [word for word in SENSITIVE_WORDS if word in text]
    if ID_CARD_RE.search(text):
        hits.append("身份证号数字模式")
    return hits


def assert_clean(text: str, target: str = "产物") -> None:
    hits = scan_sensitive(text)
    if hits:
        raise SensitiveDataError(f"{target} 含敏感字样 {hits}，已中止写出")


def atomic_write_text(path: str | Path, content: str, encoding: str = "utf-8") -> Path:
    """先写临时文件再 os.replace；写入中断不留半文件。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    try:
        temporary.write_text(content, encoding=encoding)
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return target


def atomic_write_json(path: str | Path, payload: Any) -> Path:
    return atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def build_confirmation_queue(result: EvaluationResult) -> list[dict[str, Any]]:
    """确认队列：每条命中一行，默认 pending；模型归因不自动采纳。"""
    return [
        {
            "key": f"{v.rule_id}:{v.row_number}:{v.field_path}",
            "rule_id": v.rule_id,
            "row_number": v.row_number,
            "field_path": v.field_path,
            "current_value": v.current_value,
            "suggested_value": v.suggested_value,
            "status": "pending",
        }
        for v in result.violations
    ]


def write_diff(
    result: EvaluationResult,
    out_dir: str | Path,
    view: str = "severity",
) -> Path:
    text = render_diff(result, view=view)
    assert_clean(text, "diff.md")
    return atomic_write_text(Path(out_dir) / "diff.md", text)


def write_fixed_csv(
    out_dir: str | Path,
    source_headers: list[str],
    source_rows: list[dict[str, Any]],
    confirmed: dict[str, dict[str, str]],
    *,
    confirmed_row_keys: set[int] | None = None,
) -> Path:
    """只输出已确认行的修正值；列顺序与源文件一致，金额不隐式四舍五入。"""
    target = Path(out_dir) / "fixed.csv"
    allowed = confirmed_row_keys if confirmed_row_keys is not None else set(int(k) for k in confirmed)
    rows = [row for row in source_rows if int(row.get("_row_number", 0)) in allowed]
    temporary = target.with_name(target.name + ".tmp")
    try:
        with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=source_headers, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                row_number = int(row.get("_row_number", 0))
                corrections = {int(k): v for k, v in confirmed.items()}
                changes = corrections.get(row_number, {})
                output: dict[str, str] = {}
                for header in source_headers:
                    value = changes.get(header, row.get(header, ""))
                    output[header] = "" if value is None else str(value)
                assert_clean("\n".join(output.values()), "fixed.csv")
                writer.writerow(output)
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return target


def write_receipt(out_dir: str | Path, payload: dict[str, Any]) -> Path:
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    assert_clean(text, "receipt.json")
    return atomic_write_text(Path(out_dir) / "receipt.json", text + "\n")


def scan_directory(out_dir: str | Path) -> list[str]:
    """目录级回归扫描：所有 .md/.csv/.json 产物均不得含敏感字样。"""
    hits: list[str] = []
    root = Path(out_dir)
    if not root.exists():
        return hits
    for path in root.rglob("*"):
        if path.suffix.lower() not in (".md", ".csv", ".json") or not path.is_file():
            continue
        found = scan_sensitive(path.read_text(encoding="utf-8", errors="replace"))
        if found:
            hits.append(f"{path}:{','.join(found)}")
    return hits


__all__ = [
    "SensitiveDataError", "scan_sensitive", "assert_clean", "atomic_write_text",
    "atomic_write_json", "build_confirmation_queue", "write_diff", "write_fixed_csv",
    "write_receipt", "scan_directory",
]
