from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

from metric_utils import apply_flat_to_tree, flatten_leaves

_ROOT = Path(__file__).resolve().parents[1]
_DS = _ROOT / "basemodel" / "deepseek"
if str(_DS) not in sys.path:
    sys.path.insert(0, str(_DS))

import score_runner as sr  # noqa: E402

_LEAF_KEY = re.compile(r"^(?:CC|UC|SC)\d+\.\d+$")


def apply_metric_tree(
    target: dict[str, Any],
    template_metric: dict[str, Any],
    payload: dict[str, Any],
) -> None:
    for level_key in sr.iter_first_level_keys(template_metric):
        if level_key not in payload or not isinstance(payload[level_key], dict):
            continue
        sr.apply_level_result(target, level_key, payload[level_key], template_metric[level_key])
        bucket = target[level_key]
        src = payload[level_key]
        for sk in template_metric[level_key]:
            if _LEAF_KEY.match(sk) and sk in src and isinstance(src[sk], dict):
                iss = src[sk].get("issues")
                if isinstance(iss, list):
                    bucket[sk]["issues"] = iss
    apply_flat_to_tree(target, flatten_leaves(payload))