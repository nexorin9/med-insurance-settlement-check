#!/usr/bin/env python3
"""采集真实运行截图（不是设计稿）：真实窗口 / 真实产物 / 真实终端回显。

使用 Qt offscreen 平台渲染 MainWindow.grab() 与 QPainter 绘制的真实文本输出。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from mi_settlement_check.ui.main_window import MainWindow  # noqa: E402


def render_text(path: Path, title: str, lines: list[str]) -> None:
    width, height = 1200, 900
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor("#F7F8F8"))
    painter = QPainter(image)
    font = QFont("Microsoft YaHei", 13)
    painter.setFont(font)
    painter.setPen(QColor("#1A1F24"))
    painter.drawText(24, 40, title)
    y = 76
    for line in lines[:56]:
        painter.drawText(24, y, line[:150])
        y += 15
        if y > height - 24:
            break
    painter.end()
    image.save(str(path))


def _load_chinese_font() -> None:
    """离屏渲染默认字体库为空；显式加载系统中文字体，避免截图出现方框。"""
    for candidate in (Path("/c/Windows/Fonts/msyh.ttc"), Path("C:/Windows/Fonts/msyh.ttc")):
        if candidate.exists():
            QFontDatabase.addApplicationFont(str(candidate))
            return


def capture_window(target: Path, sample: Path) -> None:
    app = QApplication.instance() or QApplication([])
    _load_chinese_font()
    window = MainWindow(ruleset_path=ROOT / "rulesets" / "settlement_v1.yaml")
    window.resize(1280, 800)
    window.show()
    window.start_import(sample)
    app.processEvents()
    pixmap = window.grab()
    if not pixmap.save(str(target)):
        raise RuntimeError(f"窗口截图保存失败：{target}")
    window.close()


def main() -> int:
    shot_dir = ROOT / "docs" / "screenshots"
    shot_dir.mkdir(parents=True, exist_ok=True)
    _app = QApplication.instance() or QApplication([])
    _load_chinese_font()
    sample = ROOT / "data" / "samples" / "settlement_2026-10.csv"
    if not sample.exists():
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "generate_sample_batch.py"), "--out", str(sample)],
            check=True,
        )
    capture_window(shot_dir / "desktop-main-window.png", sample)

    batch_dirs = sorted((ROOT / "out").glob("*")) if (ROOT / "out").exists() else []
    if batch_dirs:
        batch = batch_dirs[-1]
        diff_lines = (batch / "diff.md").read_text(encoding="utf-8").splitlines()
        fixed_lines = (batch / "fixed.csv").read_text(encoding="utf-8-sig").splitlines()
    else:
        diff_lines = ["（未找到真实 diff.md 产物）"]
        fixed_lines = ["（未找到真实 fixed.csv 产物）"]
    render_text(shot_dir / "diff-sample.png", "真实产物 · diff.md 片段", diff_lines)
    render_text(shot_dir / "fixed-csv-sample.png", "真实产物 · fixed.csv 头部", fixed_lines)

    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC)
    completed = subprocess.run(
        [sys.executable, "-m", "mi_settlement_check.cli", "validate", str(sample),
         "--out", str(ROOT / "out")],
        cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
    )
    session = (completed.stdout + completed.stderr).splitlines()
    render_text(shot_dir / "cli-validate-session.png", "真实终端 · CLI validate 回显", session)

    for path in shot_dir.glob("*.png"):
        if path.stat().st_size <= 0:
            raise RuntimeError(f"截图为空：{path}")
        print(f"{path.name}\t{path.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
