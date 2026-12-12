"""数据接入与列标准化（M3）。"""

from .aliases import ALIASES, AliasConflictError, HeaderMapping, normalize_headers
from .coerce import CoerceError, CoerceIssue, coerce_records, coerce_value, mask_case_key
from .readers import DataReadError, TableData, detect_encoding, read_table

__all__ = [
    "ALIASES", "AliasConflictError", "HeaderMapping", "normalize_headers",
    "CoerceError", "CoerceIssue", "coerce_records", "coerce_value", "mask_case_key",
    "DataReadError", "TableData", "detect_encoding", "read_table",
]
