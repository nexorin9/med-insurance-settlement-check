"""桌面界面组件：批次树 / 结果表 / 详情面板 / toast。"""

from .batch_tree import BatchTree
from .detail_panel import DetailPanel
from .result_table import ResultTable, ViolationTableModel
from .toast import Toast

__all__ = ["BatchTree", "DetailPanel", "ResultTable", "ViolationTableModel", "Toast"]
