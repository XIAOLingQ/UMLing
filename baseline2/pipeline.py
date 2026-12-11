"""Baseline 2：独立评价 → 按一级块聚合 → 汇总 Agent → 合并完整 metric。"""

from __future__ import annotations

import copy
import sys
import time
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parent
_ROOT = _DIR.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "baseline_common"))

from agent_independent import run_three_independent
from level_blocks import aggregate_level_mean_block, leaf_keys_in_level

import score_runner as sr

from config import COLLABORATION_MODE, NUM_AGENTS
from summary_agent import summarize_level_comments

_DS = _ROOT / "basemodel" / "deepseek"
if str(_DS) not in sys.path:
    sys.path.insert(0, str(_DS))


def _merge_usage(acc: dict[str, int], delta: dict[str, int]) -> None:
    for k in ("prompt_tokens", "completion_tokens", "total_tokens", "api_calls"):
        acc[k] = acc.get(k, 0) + int(delta.get(k, 0) or 0)


def score_item(
    item: dict[str, Any],
    cfg: Any,
    full_rubric: dict[str, Any],
    template: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    t0 = time.perf_counter()
    meta = {
        "collaboration_mode": COLLABORATION_MODE,
        "num_agents": NUM_AGENTS,
        "summary_agent": True,
        "merge_granularity": "first_level_block",
    }
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}

    agents, u0 = run_three_independent(
        item=item, cfg=cfg, full_rubric=full_rubric, template=template, num_agents=NUM_AGENTS
    )
    _merge_usage(usage, u0)

    final_metric = copy.deepcopy(template["metric"])

    for level_key in sr.iter_first_level_keys(template["metric"]):
        template_level = template["metric"][level_key]
        level_rubric = sr.rubric_for_level(full_rubric, level_key)
        agent_blocks = [m["metric"].get(level_key, {}) for m in agents]
        block = aggregate_level_mean_block(agent_blocks, template_level)
        leaf_names = leaf_keys_in_level(template_level)
        summary, u = summarize_level_comments(
            level_key=level_key,
            level_rubric=level_rubric,
            agent_level_blocks=agent_blocks,
            issues_by_leaf={ln: list((block.get(ln) or {}).get("issues") or []) for ln in leaf_names},
        )
        _merge_usage(usage, u)
        for ln in leaf_names:
            if ln in summary and isinstance(summary[ln], dict):
                block[ln]["comment"] = summary[ln].get("comment")
        final_metric[level_key] = block

    result = copy.deepcopy(template)
    result["name"] = item["name"]
    result["path"] = item["path"]
    result["metric"] = final_metric
    s, tot = sr.sum_metric_scores(final_metric)
    result["score"] = f"{s:.2f}"
    result["total"] = str(tot)
    result["token_usage"] = usage
    result["inference_seconds"] = round(time.perf_counter() - t0, 3)
    return result, meta