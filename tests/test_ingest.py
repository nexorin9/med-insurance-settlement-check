"""数据接入：编码探测、别名归一、类型强转与异常可观测。"""

from decimal import Decimal
from pathlib import Path

from mi_settlement_check.ingest.aliases import CANONICAL_FIELDS, normalize_headers
from mi_settlement_check.ingest.coerce import CoerceError, coerce_records, coerce_value
from mi_settlement_check.ingest.readers import DataReadError, detect_encoding, read_table


def test_utf8_sig_and_alias_normalization(tmp_path: Path) -> None:
    path = tmp_path / "utf8.csv"
    path.write_text(
        "流水号,结算期,入院途径,金额合计\nS1,2026-10,2,123.45\n",
        encoding="utf-8-sig",
    )
    mapping = normalize_headers(read_table(path).headers)
    table = read_table(path, mapping)
    assert table.encoding == "utf-8-sig"
    assert table.rows[0]["清单流水号"] == "S1"
    assert table.rows[0]["结算期间"] == "2026-10"


def test_gbk_file_is_read_explicitly(tmp_path: Path) -> None:
    path = tmp_path / "gbk.csv"
    path.write_bytes("清单流水号,入院途径\nS2,1\n".encode("gbk"))
    assert detect_encoding(path.read_bytes()) == "gbk"
    mapping = normalize_headers(read_table(path).headers)
    table = read_table(path, mapping)
    assert table.rows[0]["入院途径"] == "1"


def test_unmatched_header_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "unmatched.csv"
    path.write_text("清单流水号,未知业务列\nS3,X\n", encoding="utf-8")
    mapping = normalize_headers(read_table(path).headers)
    assert mapping.unmatched == ["未知业务列"]


def test_decimal_two_places_and_empty_value() -> None:
    assert coerce_value("金额合计", "123.45", "decimal") == Decimal("123.45")
    assert coerce_value("金额合计", "", "decimal") is None


def test_type_error_keeps_row_and_field() -> None:
    rows, issues = coerce_records([{"_row_number": "7", "入院途径": "甲"}])
    assert rows[0]["入院途径"] == "甲"
    assert issues[0].row_number == 7 and issues[0].field_path == "入院途径"
    try:
        coerce_value("入院途径", "甲", "int")
    except CoerceError as exc:
        assert "甲" in str(exc) and "入院途径" in str(exc)
    else:
        raise AssertionError("类型不符必须抛 CoerceError")


def test_overlong_field_is_observable(tmp_path: Path) -> None:
    long_value = "长" * 1200
    path = tmp_path / "long.csv"
    path.write_text(f"清单流水号,其他诊断\nS4,{long_value}\n", encoding="utf-8")
    mapping = normalize_headers(read_table(path).headers)
    table = read_table(path, mapping)
    assert len(table.rows[0]["其他诊断"]) > 1000


def test_alias_table_covers_spec_fields() -> None:
    for field in ("西药费", "中成药费", "个人负担", "费用明细日期", "金额合计"):
        assert field in CANONICAL_FIELDS


def test_unknown_encoding_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_bytes(b"\xff\xfe\x00\x81")
    try:
        detect_encoding(path.read_bytes())
    except DataReadError as exc:
        assert "UTF-8" in str(exc) and "GBK" in str(exc)
    else:
        raise AssertionError("不可解码文件必须显式报错")
