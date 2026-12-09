"""Baseline 2 实验入口（对齐 deepseek score_runner）。"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parent
_ROOT = _DIR.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "baseline_common"))

from exp_loop import run_experiment_batch  # noqa: E402

from config import COLLABORATION_MODE  # noqa: E402
from pipeline import score_item  # noqa: E402

_ACTIVE_CFG: Any = None


@dataclass
class ScoreJobConfig:
    name: str
    diagram_type: str
    metric_path: Path
    output_format_path: Path
    input_uml_path: Path
    calculate_path: Path
    output_path: Path
    system_prompt: str
    requirement: str = ""
    resume_snapshot_path: Path | None = None


def run_job(cfg: ScoreJobConfig, *, max_items: int | None = None):
    global _ACTIVE_CFG
    _ACTIVE_CFG = cfg

    def _score(item: dict[str, Any], full_rubric: dict[str, Any], template: dict[str, Any]):
        return score_item(item, cfg, full_rubric, template)

    return run_experiment_batch(
        cfg,
        collaboration_mode=COLLABORATION_MODE,
        score_one=_score,
        max_items=max_items,
    )