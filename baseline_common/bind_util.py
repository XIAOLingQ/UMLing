"""将某个 baseline 目录下的 util.start_one_session 绑定到 baseline_common.llm。"""

from __future__ import annotations

import sys
from pathlib import Path

from llm import configure_llm


def bind_baseline_util(baseline_dir: Path) -> None:
    baseline_dir = baseline_dir.resolve()
    path_str = str(baseline_dir)
    if path_str not in sys.path:
        sys.path.insert(0, path_str)
    from util import start_one_session  # noqa: WPS433 —  intentionally per-baseline module

    configure_llm(start_one_session)