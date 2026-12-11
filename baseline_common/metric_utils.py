from __future__ import annotations

import copy
import re
import statistics
from typing import Any

_LEAF_KEY = re.compile(r"^(?:CC|UC|SC)\d+\.\d+$")


def flatten_leaves(metric_tree: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}

    def walk(node: dict[str, Any]) -> None:
        for k, v in node.items():
            if isinstance(v, dict) and _LEAF_KEY.match(k):
                out[k] = v
            elif isinstance(v, dict):
                walk(v)

    walk(metric_tree)
    return out


def iter_leaf_keys(metric_tree: dict[str, Any]) -> list[str]:
    return sorted(flatten_leaves(metric_tree).keys())


def normalize_issue(text: str) -> str:
    s = (text or "").strip()
    s = re.sub(r"\s+", "", s)
    return s


def leaf_issues(leaf: dict[str, Any]) -> list[str]:
    raw = leaf.get("issues")
    if isinstance(raw, list):
        return [normalize_issue(str(x)) for x in raw if normalize_issue(str(x))]
    comment = leaf.get("comment")
    if isinstance(comment, str) and comment.strip():
        parts = re.split(r"[；;。\n]", comment.strip())
        return [normalize_issue(p) for p in parts if len(normalize_issue(p)) >= 4]
    return []


def median_score(values: list[int | None]) -> int | None:
    nums = [int(v) for v in values if v is not None]
    if not nums:
        return None
    return int(round(statistics.median(nums)))


def average_score(values: list[int | None]) -> float | None:
    """Baseline2 聚合：三 Agent 均值，保留两位小数。"""
    nums = [float(v) for v in values if v is not None]
    if not nums:
        return None
    return round(sum(nums) / len(nums), 2)


def union_issues(agent_leaves: list[dict[str, Any]]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for leaf in agent_leaves:
        for iss in leaf_issues(leaf):
            if iss not in seen:
                seen.add(iss)
                out.append(iss)
    return out


def voted_issues(agent_leaves: list[dict[str, Any]], *, min_votes: int = 2) -> list[str]:
    counts: dict[str, int] = {}
    for leaf in agent_leaves:
        for iss in set(leaf_issues(leaf)):
            counts[iss] = counts.get(iss, 0) + 1
    return sorted(k for k, c in counts.items() if c >= min_votes)


def agents_agree(metrics: list[dict[str, Any]], *, score_tolerance: int = 0) -> bool:
    if len(metrics) < 2:
        return True
    keys = iter_leaf_keys(metrics[0])
    for key in keys:
        scores: list[int] = []
        for m in metrics:
            leaf = flatten_leaves(m).get(key, {})
            s = leaf.get("score")
            if s is not None:
                scores.append(int(s))
        if len(scores) < len(metrics):
            return False
        if max(scores) - min(scores) > score_tolerance:
            return False
    return True


def majority_vote_metric(
    agent_metrics: list[dict[str, Any]],
    template_metric: dict[str, Any],
    *,
    min_issue_votes: int = 2,
) -> dict[str, Any]:
    """达到最大轮数仍未一致时，按 B3 规则逐叶子聚合。"""
    result = copy.deepcopy(template_metric)
    keys = iter_leaf_keys(template_metric)
    flat_agents = [flatten_leaves(m) for m in agent_metrics]
    res_flat = flatten_leaves(result)
    for key in keys:
        leaves = [fa.get(key, {}) for fa in flat_agents]
        scores = [lv.get("score") for lv in leaves]
        res_flat[key]["score"] = median_score(scores)
        res_flat[key]["issues"] = voted_issues(leaves, min_votes=min_issue_votes)
        comments = [str(lv.get("comment") or "") for lv in leaves if lv.get("comment")]
        res_flat[key]["comment"] = comments[0] if comments else None
    apply_flat_to_tree(result, res_flat)
    return result


def apply_flat_to_tree(metric_tree: dict[str, Any], flat: dict[str, dict[str, Any]]) -> None:
    for key, val in flat.items():
        parts = key.split(".")
        if len(parts) != 2:
            continue
        lvl, leaf = parts[0], key
        bucket = metric_tree.setdefault(lvl, {})
        bucket[leaf] = val