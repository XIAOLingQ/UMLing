from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "baseline_common"))

from exp_loop import run_experiment_batch

from config import COLLABORATION_MODE
from pipeline import score_item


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
    def _score(item, full_rubric, template):
        return score_item(item, cfg, full_rubric, template)

    return run_experiment_batch(
        cfg,
        collaboration_mode=COLLABORATION_MODE,
        score_one=_score,
        max_items=max_items,
    )