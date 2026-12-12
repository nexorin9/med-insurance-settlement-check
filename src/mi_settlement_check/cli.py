"""运维与批处理入口（同一引擎，无 GUI）。

失败可见性沿用参考实现约定：所有可修复的问题都打印成人能读懂的一句话，
非零退出，不向终端抛 traceback。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from .adapters.errors import error_payload
from .adapters.mi_platform import MiPlatformClient, PlatformError, make_idempotency_key
from .adapters.his_client import HisFetchError
from .config import ConfigError
from .engine.batch import file_sha256
from .ingest.readers import DataReadError
from .ledger.audit import AuditLog
from .ledger.db import default_db_path
from .ledger.ledger import Ledger
from .pipeline import run_validation, source_headers
from .rules.compiler import CompileError, compile_ruleset
from .rules.model import RuleType
from .rules.store import RulesetStore, compare_versions
from .rules.validate import validate_ruleset, write_coverage_report
from .workflow.artifacts import (
    atomic_write_json,
    scan_directory,
    write_fixed_csv,
)
from .workflow.confirm import ConfirmationStore
from .workflow.state import BatchStateMachine, IllegalTransitionError, PRIMARY_STATES

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def log(event: str, **fields: Any) -> None:
    payload = {"event": event, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
    payload.update(fields)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True), flush=True)


def _default_ruleset() -> Path:
    return PROJECT_ROOT / "rulesets" / "settlement_v1.yaml"


def _load_confirmations(run_dir: Path, audit: AuditLog | None = None) -> ConfirmationStore:
    store = ConfirmationStore(audit_sink=audit.append if audit else None)
    queue_path = run_dir / "queue.json"
    if queue_path.exists():
        store.load_queue(json.loads(queue_path.read_text(encoding="utf-8")))
    saved = run_dir / "confirmations.json"
    if saved.exists():
        for key, raw in json.loads(saved.read_text(encoding="utf-8")).items():
            if key in store.items:
                item = store.items[key]
                item.status = raw["status"]
                item.new_value = raw.get("new_value", "")
                item.operator = raw.get("operator", "")
    return store


def _save_confirmations(run_dir: Path, store: ConfirmationStore) -> None:
    atomic_write_json(run_dir / "confirmations.json", store.to_dict())


def cmd_rules(args: argparse.Namespace) -> int:
    ruleset = compile_ruleset(args.ruleset)
    report = validate_ruleset(ruleset)
    coverage = write_coverage_report(report, args.coverage or PROJECT_ROOT / "rulesets" / "coverage_report.json")
    if args.check:
        if not report.ok:
            log("rules_check_failed", errors=report.to_dict())
            return 1
        log("rules_check_passed", rule_count=report.rule_count, coverage_report=str(coverage))
        return 0
    log("rules_list", version=ruleset.version, count=len(ruleset.rules))
    for rule in ruleset.rules:
        print(
            f"{rule.id}\t{rule.type.value}\t{rule.field_path}\t{rule.basis}\t"
            f"{rule.severity.value}\t{rule.layer.value}\t{rule.coverage.value}"
        )
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    run = run_validation(
        args.input,
        args.ruleset,
        args.out,
        region=args.region,
        batch_ref=args.batch_ref,
        dictionaries_loaded=args.dictionaries_loaded,
    )
    summary = run.summary
    atomic_write_json(run.out_dir / "headers.json", source_headers(run))
    atomic_write_json(
        run.out_dir / "rows.json",
        [{k: (str(v) if v is not None else "") for k, v in row.items()} for row in run.rows],
    )
    log(
        "validate_done",
        batch_ref=summary["batch_ref"],
        ruleset_version=summary["ruleset_version"],
        total_rows=summary["total_rows"],
        violation_count=summary["violation_count"],
        per_rule_counts=summary["per_rule_counts"],
        indeterminate_count=summary["indeterminate_count"],
        elapsed_ms=round((time.perf_counter() - started) * 1000, 3),
        diff=str(run.out_dir / "diff.md"),
    )
    if args.strict and summary["violation_count"] > 0:
        return 2
    return 0


def cmd_dictionaries(args: argparse.Namespace) -> int:
    marker = PROJECT_ROOT / "rulesets" / "dictionaries.json"
    loaded = marker.exists() or os.environ.get("MI_DICTIONARIES_LOADED") == "1"
    log(
        "dictionaries_status",
        loaded=loaded,
        source=str(marker) if marker.exists() else "MI_DICTIONARIES_LOADED",
        note="字典未装载时相关规则判不可判定，不默认通过",
    )
    return 0


def cmd_confirm(args: argparse.Namespace) -> int:
    run_dir = Path(args.out) / args.batch_ref
    if not run_dir.exists():
        raise ValueError(f"批次目录不存在：{run_dir}；请先运行 validate")
    ledger = Ledger(default_db_path(PROJECT_ROOT))
    audit = AuditLog(default_db_path(PROJECT_ROOT))
    store = _load_confirmations(run_dir, audit)
    item = None
    if args.accept or args.reject or args.withdraw:
        key = args.accept or args.reject or args.withdraw or ""
        if args.accept:
            item = store.adopt(key, args.operator, args.batch_ref, args.ruleset_version)
        elif args.reject:
            item = store.reject(key, args.operator, args.batch_ref, args.ruleset_version)
        else:
            item = store.withdraw(key, args.operator, args.batch_ref, args.ruleset_version)
    if args.accept_all:
        for key in list(store.items):
            if store.items[key].status == "pending":
                store.adopt(key, args.operator, args.batch_ref, args.ruleset_version)
    changes = store.corrections_by_row()
    rows_path = run_dir / "rows.json"
    if rows_path.exists():
        rows = json.loads(rows_path.read_text(encoding="utf-8"))
        target = write_fixed_csv(
            run_dir, source_headers_from_dir(run_dir), rows,
            {str(k): v for k, v in changes.items()},
            confirmed_row_keys=store.confirmed_row_numbers(),
        )
        log("fixed_csv_written", path=str(target), confirmed_rows=len(store.confirmed_row_numbers()))
        batch = ledger.get_batch(args.batch_ref)
        if batch is not None and batch["status"] == "已校验":
            ledger.set_status(args.batch_ref, "待确认")
    _save_confirmations(run_dir, store)
    log(
        "confirm_done",
        batch_ref=args.batch_ref,
        accepted=sum(1 for i in store.items.values() if i.status == "accepted"),
        rejected=sum(1 for i in store.items.values() if i.status == "rejected"),
        pending=sum(1 for i in store.items.values() if i.status == "pending"),
        item=item.key if item else "",
    )
    return 0


def source_headers_from_dir(run_dir: Path) -> list[str]:
    path = run_dir / "headers.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return []


def cmd_precheck(args: argparse.Namespace) -> int:
    run_dir = Path(args.out) / args.batch_ref
    batch_path = run_dir / "batch.json"
    summary_path = run_dir / "summary.json"
    if not batch_path.exists() or not summary_path.exists():
        raise ValueError(f"批次产物不完整：{run_dir}；请先运行 validate")
    batch = json.loads(batch_path.read_text(encoding="utf-8"))
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    idempotency_key = make_idempotency_key(
        args.batch_ref, summary["ruleset_version"], batch["file_hash"]
    )
    payload = {
        "period": batch["period"], "region": batch["region"],
        "ruleset_version": summary["ruleset_version"],
        "row_count": summary["total_rows"], "file_hash": batch["file_hash"],
        "idempotency_key": idempotency_key,
    }
    with _client_ctx(args.out) as client:
        result = client.precheck(args.batch_ref, payload)
    log("precheck_passed", batch_ref=args.batch_ref, idempotency_key=idempotency_key, result=result["passed"])
    return 0


class _client_ctx:
    """兼容 with 语法的轻量上下文（Py3.10 起 httpx.Client 本身也支持）。"""

    def __init__(self, out_dir: str):
        self.out_dir = out_dir
        self.client: MiPlatformClient | None = None

    def __enter__(self) -> MiPlatformClient:
        self.client = MiPlatformClient(out_dir=self.out_dir)
        return self.client

    def __exit__(self, *exc: Any) -> None:
        if self.client:
            self.client.close()


def cmd_upload(args: argparse.Namespace) -> int:
    run_dir = Path(args.out) / args.batch_ref
    batch_path = run_dir / "batch.json"
    summary_path = run_dir / "summary.json"
    fixed = run_dir / "fixed.csv"
    if not fixed.exists() or not batch_path.exists() or not summary_path.exists():
        raise ValueError(f"上传前置产物缺失：{run_dir}；请先确认并生成 fixed.csv")
    batch = json.loads(batch_path.read_text(encoding="utf-8"))
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    key = make_idempotency_key(args.batch_ref, summary["ruleset_version"], batch["file_hash"])
    confirmations = _load_confirmations(run_dir)
    rows = confirmations.confirmed_row_numbers()
    with _client_ctx(args.out) as client:
        result = client.upload(args.batch_ref, fixed.read_bytes(), idempotency_key=key, confirmed_rows=sorted(rows))
    log("upload_done", batch_ref=args.batch_ref, idempotency_key=key, result=result)
    return 0


def cmd_receipts(args: argparse.Namespace) -> int:
    run_dir = Path(args.out) / args.batch_ref
    with _client_ctx(args.out) as client:
        receipt = client.receipt(args.batch_ref)
    log("receipt_queried", batch_ref=args.batch_ref, state=receipt["state"], receipt_no=receipt["receipt_no"])
    if receipt["state"] == "returned":
        machine = BatchStateMachine()
        machine.current[args.batch_ref] = "已提交"
        machine.return_for_edit(args.batch_ref, receipt["reason"] or "平台退回")
        log("batch_returned", batch_ref=args.batch_ref, reason=receipt["reason"])
    elif receipt["state"] == "accepted":
        ledger = Ledger(default_db_path(PROJECT_ROOT))
        if ledger.get_batch(args.batch_ref):
            ledger.set_status(args.batch_ref, "已回执", receipt["receipt_no"])
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    input_dir = Path(args.input_dir)
    files = sorted([*input_dir.glob("*.csv"), *input_dir.glob("*.xlsx")])
    if not files:
        raise ValueError(f"目录内没有 CSV/XLSX 清单：{input_dir}")
    results: list[dict[str, Any]] = []
    for path in files:
        started = time.perf_counter()
        try:
            run = run_validation(path, args.ruleset, args.out, region=args.region)
            atomic_write_json(run.out_dir / "headers.json", source_headers(run))
            atomic_write_json(
                run.out_dir / "rows.json",
                [{k: (str(v) if v is not None else "") for k, v in row.items()} for row in run.rows],
            )
            results.append({
                "file": path.name, "batch_ref": run.batch.batch_ref,
                "violations": run.result.total_violations,
                "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
                "status": "ok",
            })
        except (ValueError, OSError) as exc:
            results.append({"file": path.name, "status": "failed", "reason": str(exc)})
    summary_path = Path(args.out) / "batch_summary.json"
    atomic_write_json(summary_path, {"results": results, "count": len(results)})
    log("batch_done", summary=str(summary_path), count=len(results))
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    hits = scan_directory(args.scan)
    if hits:
        log("audit_scan_failed", hits=hits)
        return 1
    log("audit_scan_passed", path=str(args.scan), state_machine=list(PRIMARY_STATES))
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    checks: list[dict[str, Any]] = []
    for module in ("httpx", "openpyxl", "pytest"):
        try:
            __import__(module)
            checks.append({"name": module, "status": "PASS"})
        except ImportError:
            checks.append({"name": module, "status": "FAIL", "fix": f"pip install {module}"})
    ruleset = _default_ruleset()
    checks.append({
        "name": "ruleset",
        "status": "PASS" if ruleset.exists() else "FAIL",
        "path": str(ruleset),
        "fix": "" if ruleset.exists() else "从发布包恢复 rulesets/settlement_v1.yaml",
    })
    env_names = ["MODEL_BASE_URL", "MODEL_API_KEY", "MI_SETTLEMENT_BASE_URL", "MI_SETTLEMENT_TOKEN"]
    for name in env_names:
        checks.append({
            "name": name,
            "status": "PASS" if os.environ.get(name) else "WARN",
            "fix": "" if os.environ.get(name) else f"按 .env.example 设置 {name} 后重试",
        })
    for check in checks:
        log("doctor_check", **check)
    return 1 if any(c["status"] == "FAIL" for c in checks) else 0


def cmd_version(args: argparse.Namespace) -> int:
    from . import __version__
    print(__version__)
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    if not Path(args.input).exists():
        raise ValueError(f"输入文件不存在：{args.input}")
    from .pipeline import bind_entities
    from .ingest.aliases import normalize_headers
    from .ingest.coerce import coerce_records
    from .ingest.readers import read_table
    mapping = normalize_headers(read_table(args.input).headers)
    rows, _ = coerce_records(read_table(args.input, mapping).rows)
    bind_entities(rows)
    payload = compare_versions(args.old, args.new, rows, args.out, args.batch_ref)
    log("version_compared", batch_ref=args.batch_ref, flips=len(payload["flips"]))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m mi_settlement_check.cli", description="医保结算清单合规校验")
    parser.add_argument("--version", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_rules = sub.add_parser("rules", help="列出 / 校验规则集")
    p_rules.add_argument("--ruleset", default=str(_default_ruleset()))
    p_rules.add_argument("--coverage", default="")
    p_rules.add_argument("--check", action="store_true")
    p_rules.set_defaults(func=cmd_rules)

    p_validate = sub.add_parser("validate", help="读清单并产出差异说明")
    p_validate.add_argument("input")
    p_validate.add_argument("--ruleset", default=str(_default_ruleset()))
    p_validate.add_argument("--out", default=str(PROJECT_ROOT / "out"))
    p_validate.add_argument("--region", default="*")
    p_validate.add_argument("--batch-ref", default="")
    p_validate.add_argument("--dictionaries-loaded", action="store_true")
    p_validate.add_argument("--strict", action="store_true")
    p_validate.set_defaults(func=cmd_validate)

    p_dict = sub.add_parser("dictionaries", help="查询字典装载状态")
    p_dict.set_defaults(func=cmd_dictionaries)

    p_confirm = sub.add_parser("confirm", help="采纳 / 驳回 / 撤回")
    p_confirm.add_argument("--out", default=str(PROJECT_ROOT / "out"))
    p_confirm.add_argument("--batch-ref", required=True)
    p_confirm.add_argument("--accept", default="")
    p_confirm.add_argument("--reject", default="")
    p_confirm.add_argument("--withdraw", default="")
    p_confirm.add_argument("--accept-all", action="store_true")
    p_confirm.add_argument("--operator", default="结算专员")
    p_confirm.add_argument("--ruleset-version", default="v1.0")
    p_confirm.add_argument("--input", default="")
    p_confirm.add_argument("--period", default="")
    p_confirm.add_argument("--region", default="*")
    p_confirm.set_defaults(func=cmd_confirm)

    for name, func in (("precheck", cmd_precheck), ("upload", cmd_upload), ("receipts", cmd_receipts)):
        p = sub.add_parser(name, help=f"医保平台 {name}")
        p.add_argument("--out", default=str(PROJECT_ROOT / "out"))
        p.add_argument("--batch-ref", required=True)
        p.set_defaults(func=func)

    p_batch = sub.add_parser("batch", help="批处理一个目录下的多个清单")
    p_batch.add_argument("input_dir")
    p_batch.add_argument("--ruleset", default=str(_default_ruleset()))
    p_batch.add_argument("--out", default=str(PROJECT_ROOT / "out"))
    p_batch.add_argument("--region", default="*")
    p_batch.set_defaults(func=cmd_batch)

    p_audit = sub.add_parser("audit", help="产物脱敏扫描")
    p_audit.add_argument("--scan", default=str(PROJECT_ROOT / "out"))
    p_audit.set_defaults(func=cmd_audit)

    p_doctor = sub.add_parser("doctor", help="依赖 / 配置 / 语料自检")
    p_doctor.set_defaults(func=cmd_doctor)

    p_compare = sub.add_parser("compare", help="同批次规则集换版对拍")
    p_compare.add_argument("input")
    p_compare.add_argument("--old", required=True)
    p_compare.add_argument("--new", required=True)
    p_compare.add_argument("--out", default=str(PROJECT_ROOT / "out"))
    p_compare.add_argument("--batch-ref", default="version-compare")
    p_compare.set_defaults(func=cmd_compare)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "version", False):
        return cmd_version(args)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    try:
        return int(args.func(args) or 0)
    except (ConfigError, CompileError, DataReadError, PlatformError, HisFetchError,
            IllegalTransitionError, ValueError, KeyError, OSError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
