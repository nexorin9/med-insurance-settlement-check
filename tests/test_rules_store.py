"""规则集版本化：原子写、版本记录、升级保护与版本对拍。"""

import json
from pathlib import Path

from mi_settlement_check.rules.store import RulesetStore, compare_versions, content_hash


def test_install_and_active_version(tmp_path: Path, ruleset_path: Path) -> None:
    store = RulesetStore(tmp_path / "ledger.sqlite3", tmp_path / "managed")
    version = store.install(ruleset_path, "v1.0", region="*", effective_period="2026-10")
    assert version.content_sha256 == content_hash(ruleset_path.read_bytes())
    assert store.active_version("*", "2026-10") is not None
    assert store.active_version("不存在", "1999-01") is None
    assert store.reconcile_hash("v1.0") is True
    assert Path(version.path).exists()


def test_upgrade_preserves_manual_field(tmp_path: Path, ruleset_path: Path) -> None:
    store = RulesetStore(tmp_path / "ledger.sqlite3", tmp_path / "managed")
    report = store.upgrade(
        ruleset_path, "v1.1",
        manual_overrides={"R001": {"description": "人工补充：需核对院内流水号生成规则"}},
        report_dir=tmp_path / "out",
        effective_period="2026-11",
    )
    report_file = json.loads((tmp_path / "out" / "upgrade_report.json").read_text(encoding="utf-8"))
    assert report_file["conflicts"]
    assert any("人工补充" in item.get("kept_value", "") for item in report_file["conflicts"])
    assert store.active_version("*", "2026-11") is not None


def test_version_diff_has_flips(tmp_path: Path, ruleset_path: Path) -> None:
    source = ruleset_path.read_text(encoding="utf-8")
    changed = source.replace("allowed: [1, 2, 3, 9]", "allowed: [1, 2]", 1)
    new_path = tmp_path / "settlement_v2.yaml"
    new_path.write_text(changed, encoding="utf-8")
    rows = [{"_row_number": 1, "入院途径": 9}]
    payload = compare_versions(ruleset_path, new_path, rows, tmp_path / "out", "batch-1")
    assert any(f["direction"] == "pass_to_fail" for f in payload["flips"])
    assert (tmp_path / "out" / "version_diff.json").exists()
