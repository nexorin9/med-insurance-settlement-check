"""别名覆盖 spec 全量字段、两类冲突与 unmatched 提示。"""

import pytest

from mi_settlement_check.ingest.aliases import (
    ALIASES, CANONICAL_FIELDS, AliasConflictError, normalize_headers,
)


def test_alias_covers_all_spec_fields() -> None:
    for field in CANONICAL_FIELDS:
        assert field in ALIASES and ALIASES[field]


def test_raw_name_mapping_to_two_canonicals(monkeypatch: pytest.MonkeyPatch) -> None:
    from mi_settlement_check.ingest import aliases

    monkeypatch.setitem(aliases.ALIASES, "西药编码", ("西药编码", "主要诊断代码"))
    with pytest.raises(AliasConflictError) as exc:
        aliases.build_alias_index()
    assert "主要诊断代码" in str(exc)


def test_two_raw_names_to_one_canonical() -> None:
    with pytest.raises(AliasConflictError) as exc:
        normalize_headers(["清单流水号", "结算清单流水号"])
    assert "清单流水号" in str(exc)


def test_unmatched_list() -> None:
    mapping = normalize_headers(["清单流水号", "无法识别的字段"])
    assert mapping.canonical_to_raw["清单流水号"] == "清单流水号"
    assert mapping.unmatched == ["无法识别的字段"]
