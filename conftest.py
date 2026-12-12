"""pytest 全局配置：无显示环境下使用 Qt offscreen 平台。"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture(scope="session")
def project_root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def ruleset_path(project_root: Path) -> Path:
    return project_root / "rulesets" / "settlement_v1.yaml"


@pytest.fixture(scope="session")
def sample_csv(tmp_path_factory: pytest.TempPathFactory) -> Path:
    target = tmp_path_factory.mktemp("samples") / "settlement_2026-10.csv"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_sample_batch.py"), "--out", str(target)],
        check=True,
        capture_output=True,
    )
    return target
