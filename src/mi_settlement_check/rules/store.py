"""规则集版本化存储：内容哈希、原子写、升级保护与版本对拍。

参考 great_expectations/agent_skills/installer.py 的 read_skill_manifest /
_is_unmodified（manifest + 内容哈希）与 staged write → rename 原子换位。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..engine.evaluator import EvaluationContext, evaluate_rows
from ..engine.results import EvaluationResult
from ..ledger.db import connect, init_db
from .compiler import compile_ruleset


def content_hash(data: bytes | str) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def atomic_write_bytes(path: str | Path, data: bytes) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    try:
        temporary.write_bytes(data)
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return target


@dataclass
class InstalledVersion:
    id: int = 0
    version: str = ""
    region: str = "*"
    effective_period: str = ""
    content_sha256: str = ""
    stored_at: str = ""
    origin: str = "system"
    path: str = ""


class RulesetStore:
    """规则集版本记录 + 受管副本目录。"""

    def __init__(self, db_path: str | Path, managed_dir: str | Path):
        self.db_path = Path(db_path)
        self.managed_dir = Path(managed_dir)
        init_db(self.db_path)
        self.managed_dir.mkdir(parents=True, exist_ok=True)

    def install(
        self,
        source: str | Path,
        version: str,
        region: str = "*",
        effective_period: str = "",
        origin: str = "system",
    ) -> InstalledVersion:
        raw = Path(source).read_bytes()
        digest = content_hash(raw)
        target = self.managed_dir / f"settlement_{version}.yaml"
        atomic_write_bytes(target, raw)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with connect(self.db_path) as db:
            existing = db.execute(
                "SELECT * FROM ruleset_versions WHERE version=? AND region=? AND effective_period=?",
                (version, region, effective_period),
            ).fetchone()
            if existing is not None:
                return InstalledVersion(**dict(existing))
            db.execute(
                "INSERT INTO ruleset_versions(version,region,effective_period,content_sha256,stored_at,origin,path) "
                "VALUES(?,?,?,?,?,?,?)",
                (version, region, effective_period, digest, now, origin, str(target)),
            )
            row = db.execute(
                "SELECT * FROM ruleset_versions WHERE version=? AND region=? AND effective_period=?",
                (version, region, effective_period),
            ).fetchone()
        return InstalledVersion(**dict(row))

    def active_version(self, region: str, period: str = "") -> InstalledVersion | None:
        """按统筹区 + 生效期间查当前版本；无匹配或有歧义均返回 None。"""
        with connect(self.db_path) as db:
            rows = db.execute(
                "SELECT * FROM ruleset_versions WHERE region IN (?, '*') AND effective_period IN (?, '')",
                (region, period),
            ).fetchall()
        if len(rows) != 1:
            return None
        return InstalledVersion(**dict(rows[0]))

    def versions(self) -> list[InstalledVersion]:
        with connect(self.db_path) as db:
            rows = db.execute("SELECT * FROM ruleset_versions ORDER BY id").fetchall()
        return [InstalledVersion(**dict(r)) for r in rows]

    def reconcile_hash(self, version: str) -> bool:
        record = next((v for v in self.versions() if v.version == version), None)
        if record is None or not Path(record.path).exists():
            return False
        return content_hash(Path(record.path).read_bytes()) == record.content_sha256

    def upgrade(
        self,
        source: str | Path,
        version: str,
        manual_overrides: dict[str, dict[str, str]] | None = None,
        report_dir: str | Path | None = None,
        region: str = "*",
        effective_period: str = "",
    ) -> dict[str, Any]:
        """只替换系统自己写过的字段；人工改动保留并列入升级报告。"""
        raw = Path(source).read_bytes()
        text = raw.decode("utf-8")
        conflicts: list[dict[str, str]] = []
        for rule_id, changes in (manual_overrides or {}).items():
            for field, manual_value in changes.items():
                pattern = re.compile(
                    rf"(?m)^(\s*{re.escape(field)}:\s*).*?(?=\n|$)"
                )
                # 只在目标 rule 的块内替换，避免误伤其他规则
                block = re.search(
                    rf"(?ms)^  - id: {re.escape(rule_id)}\n(.*?)(?=^  - id: |\Z)", text
                )
                if block is None:
                    conflicts.append(
                        {"rule_id": rule_id, "field": field, "reason": "目标规则在新版中不存在"}
                    )
                    continue
                new_block, count = pattern.subn(rf"\g<1>{manual_value}", block.group(1))
                if count == 0:
                    conflicts.append(
                        {"rule_id": rule_id, "field": field, "reason": "字段在新版中不存在"}
                    )
                    continue
                text = text[: block.start(1)] + new_block + text[block.end(1) :]
                conflicts.append(
                    {
                        "rule_id": rule_id,
                        "field": field,
                        "reason": "人工改动保留",
                        "kept_value": manual_value,
                    }
                )
        installed = self.install(
            self._write_staged(text), version, region, effective_period, origin="system"
        )
        report = {
            "version": version,
            "content_sha256": installed.content_sha256,
            "conflicts": conflicts,
            "policy": "only_system_managed_fields_replaced",
        }
        if report_dir is not None:
            target = Path(report_dir) / "upgrade_report.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8"
            )
        return report

    def _write_staged(self, text: str) -> Path:
        target = self.managed_dir / "_staged_upgrade.yaml"
        atomic_write_bytes(target, text.encode("utf-8"))
        return target


def _violation_keys(result: EvaluationResult) -> dict[tuple[int, str], list[str]]:
    keys: dict[tuple[int, str], list[str]] = {}
    for violation in result.violations:
        keys.setdefault((violation.row_number, violation.field_path), []).append(violation.rule_id)
    return keys


def compare_versions(
    old_ruleset_path: str | Path,
    new_ruleset_path: str | Path,
    rows: list[dict[str, Any]],
    out_dir: str | Path,
    batch_ref: str = "",
) -> dict[str, Any]:
    """同批次两版规则各跑一遍，产出结论翻转清单；旧结果不覆盖。"""
    old_result = evaluate_rows(rows, compile_ruleset(old_ruleset_path), EvaluationContext(), batch_ref)
    new_result = evaluate_rows(rows, compile_ruleset(new_ruleset_path), EvaluationContext(), batch_ref)
    old_keys = _violation_keys(old_result)
    new_keys = _violation_keys(new_result)
    flips: list[dict[str, Any]] = []
    for key in sorted(set(old_keys) | set(new_keys)):
        before = old_keys.get(key, [])
        after = new_keys.get(key, [])
        if set(before) == set(after):
            continue
        direction = "pass_to_fail" if not before and after else (
            "fail_to_pass" if before and not after else "rule_changed"
        )
        flips.append(
            {
                "row_number": key[0],
                "field_path": key[1],
                "direction": direction,
                "old_rule_ids": before,
                "new_rule_ids": after,
            }
        )
    payload = {
        "batch_ref": batch_ref,
        "old_version": old_result.ruleset_version,
        "new_version": new_result.ruleset_version,
        "flips": flips,
        "pass_to_fail_count": sum(1 for f in flips if f["direction"] == "pass_to_fail"),
        "fail_to_pass_count": sum(1 for f in flips if f["direction"] == "fail_to_pass"),
        "old_summary": old_result.summary(),
        "new_summary": new_result.summary(),
    }
    target = Path(out_dir) / "version_diff.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return payload
