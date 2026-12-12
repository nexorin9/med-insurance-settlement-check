"""批次定义、分区键与新鲜度诊断（M4/M9）。

参考 great_expectations/core/batch_definition.py 的 BatchDefinition +
ColumnPartitioner/FileNamePartitioner：批次绑定到结算期 + 统筹区分区键。
批次歧义时返回 None，不猜。
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from ..ingest.aliases import REQUIRED_FIELDS


@dataclass(frozen=True)
class Batch:
    period: str
    region: str
    batch_ref: str
    source_path: str
    file_hash: str
    row_count: int

    def to_dict(self) -> dict[str, object]:
        return {
            "period": self.period,
            "region": self.region,
            "batch_ref": self.batch_ref,
            "source_path": self.source_path,
            "file_hash": self.file_hash,
            "row_count": self.row_count,
        }


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_batch(
    source_path: str | Path,
    rows: list[dict[str, object]],
    region: str = "*",
    batch_ref: str = "",
) -> Batch:
    path = Path(source_path)
    digest = file_sha256(path)
    periods = {str(row.get("结算期间") or "").strip() for row in rows}
    periods.discard("")
    if len(periods) != 1:
        raise ValueError(f"批次必须绑定唯一结算期间，实际得到 {sorted(periods)}")
    period = periods.pop()
    safe_region = re.sub(r"[^A-Za-z0-9_-]+", "ALL", region).strip("-") or "ALL"
    ref = batch_ref or f"{period}-{safe_region}-{digest[:8]}"
    return Batch(period, region, ref, str(path), digest, len(rows))


def resolve_active_batch(candidates: Iterable[Batch]) -> Batch | None:
    """批次歧义安全阀：0 个或多个候选都返回 None。"""
    items = list(candidates)
    return items[0] if len(items) == 1 else None


def freshness_diagnostics(batch: Batch, existing_hash: str | None) -> dict[str, object]:
    needs_recompute = existing_hash is None or existing_hash != batch.file_hash
    return {
        "batch_ref": batch.batch_ref,
        "needs_recompute": needs_recompute,
        "reason": "无历史结果" if existing_hash is None else (
            "文件哈希变化" if needs_recompute else "与上次结果一致"
        ),
        "required_fields": list(REQUIRED_FIELDS),
    }
