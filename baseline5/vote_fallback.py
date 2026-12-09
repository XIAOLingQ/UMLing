"""未达成共识时按 Baseline3 规则多数投票（本目录内实现，不经过统一策略类）。"""

from __future__ import annotations

import copy
from typing import Any

from metric_utils import apply_flat_to_tree, flatten_leaves, median_score, voted_issues


def fallback_majority_vote(
    agent_metrics: list[dict[str, Any]],
    template_metric: dict[str, Any],
    *,
    min_issue_votes: int,
) -> dict[str, Any]:
    result = copy.deepcopy(template_metric)
    flat_agents = [flatten_leaves(m) for m in agent_metrics]
    res_flat = flatten_leaves(result)
    for key in res_flat:
        leaves = [fa[key] for fa in flat_agents if key in fa]
        res_flat[key]["score"] = median_score([lv.get("score") for lv in leaves])
        res_flat[key]["issues"] = voted_issues(leaves, min_votes=min_issue_votes)
        comments = [str(lv.get("comment") or "") for lv in leaves if lv.get("comment")]
        res_flat[key]["comment"] = comments[0] if comments else None
    apply_flat_to_tree(result, res_flat)
    return result