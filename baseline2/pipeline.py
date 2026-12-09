"""Baseline 2：独立评价 + 均值聚合 + issues 并集 + 汇总 Agent。"""

from __future__ import annotations

import copy
import re
import sys
import time
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parent
_ROOT = _DIR.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "baseline_common"))

from agent_independent import run_three_independent  # noqa: E402
from metric_utils import apply_flat_to_tree, average_score, flatten_leaves, union_issues  # noqa: E402

import score_runner as sr  # noqa: E402

from config import COLLABORATION_MODE, NUM_AGENTS  # noqa: E402
from summary_agent import summarize_level_comments  # noqa: E402

_DS = _ROOT / "basemodel" / "deepseek"
if str(_DS) not in sys.path:
    sys.path.insert(0, str(_DS))

_LEAF = re.compile(r"^(?:CC|UC|SC)\d+\.\d+$")


def _merge_usage(acc: dict[str, int], delta: dict[str, int]) -> None:
    for k in ("prompt_tokens", "completion_tokens", "total_tokens", "api_calls"):
        acc[k] = acc.get(k, 0) + int(delta.get(k, 0) or 0)


def _leaf_names(template_metric: dict[str, Any], level_key: str) -> list[str]:
    return [k for k in template_metric.get(level_key, {}) if _LEAF.match(k)]


def score_item(
    item: dict[str, Any],
    cfg: Any,
    full_rubric: dict[str, Any],
    template: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    t0 = time.perf_counter()
    meta = {"collaboration_mode": COLLABORATION_MODE, "num_agents": NUM_AGENTS, "summary_agent": True}
    agents, usage = run_three_independent(
        item=item, cfg=cfg, full_rubric=full_rubric, template=template, num_agents=NUM_AGENTS
    )

    result = copy.deepcopy(template)
    result["metric"] = copy.deepcopy(template["metric"])
    flat_agents = [flatten_leaves(m["metric"]) for m in agents]
    res_flat = flatten_leaves(result["metric"])

    for key in list(res_flat.keys()):
        leaves = [fa[key] for fa in flat_agents if key in fa]
        res_flat[key]["score"] = average_score([lv.get("score") for lv in leaves])
        res_flat[key]["issues"] = union_issues(leaves)

    for level_key in sr.iter_first_level_keys(template["metric"]):
        leaf_names = _leaf_names(template["metric"], level_key)
        summary, u = summarize_level_comments(
            level_key=level_key,
            level_rubric=sr.rubric_for_level(full_rubric, level_key),
            agent_level_blocks=[m["metric"].get(level_key, {}) for m in agents],
            issues_by_leaf={ln: list(res_flat[ln].get("issues") or []) for ln in leaf_names},
        )
        _merge_usage(usage, u)
        for ln in leaf_names:
            if ln in summary and isinstance(summary[ln], dict):
                res_flat[ln]["comment"] = summary[ln].get("comment")

    apply_flat_to_tree(result["metric"], res_flat)
    result["name"] = item["name"]
    result["path"] = item["path"]
    s, tot = sr.sum_metric_scores(result["metric"])
    result["score"] = str(s)
    result["total"] = str(tot)
    result["token_usage"] = usage
    result["inference_seconds"] = round(time.perf_counter() - t0, 3)
    return result, meta