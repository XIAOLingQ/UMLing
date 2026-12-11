"""一级指标块（CC1 / UC2 …）上的合并与一致判定。"""

from __future__ import annotations

import copy
import re
from typing import Any

from metric_utils import agents_agree, average_score, median_score, union_issues, voted_issues

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_DS = _ROOT / "basemodel" / "deepseek"
if str(_DS) not in sys.path:
    sys.path.insert(0, str(_DS))

import score_runner as sr  # noqa: E402

_LEAF = re.compile(r"^(?:CC|UC|SC)\d+\.\d+$")


def wrap_level(level_key: str, block: dict[str, Any]) -> dict[str, Any]:
    return {level_key: copy.deepcopy(block)}


def agents_agree_on_level(
    agent_full_metrics: list[dict[str, Any]],
    level_key: str,
    *,
    score_tolerance: int = 0,
) -> bool:
    mini = [wrap_level(level_key, m.get("metric", m).get(level_key, {})) for m in agent_full_metrics]
    return agents_agree(mini, score_tolerance=score_tolerance)


def normalize_level_payload(level_key: str, parsed: dict[str, Any]) -> dict[str, Any]:
    if level_key in parsed and isinstance(parsed[level_key], dict):
        return parsed[level_key]
    return parsed


def apply_level_to_metric(
    metric_tree: dict[str, Any],
    level_key: str,
    template_level: dict[str, Any],
    block_payload: dict[str, Any],
) -> None:
    inner = normalize_level_payload(level_key, block_payload)
    sr.apply_level_result(metric_tree, level_key, inner, template_level)
    bucket = metric_tree.setdefault(level_key, copy.deepcopy(template_level))
    for sk, tpl in template_level.items():
        if not _LEAF.match(sk):
            continue
        if sk in inner and isinstance(inner[sk], dict):
            iss = inner[sk].get("issues")
            if isinstance(iss, list):
                bucket.setdefault(sk, copy.deepcopy(tpl))
                bucket[sk]["issues"] = iss


def leaf_keys_in_level(template_level: dict[str, Any]) -> list[str]:
    return [k for k in template_level if _LEAF.match(k)]


def count_scored_in_block(block: dict[str, Any], template_level: dict[str, Any]) -> int:
    n = 0
    for sk in leaf_keys_in_level(template_level):
        leaf = block.get(sk)
        if isinstance(leaf, dict) and leaf.get("score") is not None:
            n += 1
    return n


def merge_block_payload(
    base_block: dict[str, Any],
    template_level: dict[str, Any],
    parsed: dict[str, Any],
    level_key: str,
) -> dict[str, Any]:
    """解析 LLM 块输出；若未写入任何有效分则保留 base_block。"""
    before = count_scored_in_block(base_block, template_level)
    temp_metric = {level_key: copy.deepcopy(base_block)}
    apply_level_to_metric(temp_metric, level_key, template_level, parsed)
    out = temp_metric[level_key]
    after = count_scored_in_block(out, template_level)
    if after == 0 and before > 0:
        return copy.deepcopy(base_block)
    return out


def aggregate_level_mean_block(
    agent_level_blocks: list[dict[str, Any]],
    template_level: dict[str, Any],
) -> dict[str, Any]:
    """Baseline2：块内叶子分均值（两位小数）+ issues 并集。"""
    result = copy.deepcopy(template_level)
    for sk in leaf_keys_in_level(template_level):
        leaves = [blk.get(sk, {}) for blk in agent_level_blocks if isinstance(blk.get(sk), dict)]
        if not leaves:
            continue
        result[sk] = copy.deepcopy(template_level.get(sk, {"score": None, "comment": None, "issues": []}))
        result[sk]["score"] = average_score([lv.get("score") for lv in leaves])
        result[sk]["issues"] = union_issues(leaves)
        result[sk]["comment"] = None
    return result


def aggregate_level_median_block(
    agent_level_blocks: list[dict[str, Any]],
    template_level: dict[str, Any],
    *,
    min_issue_votes: int = 2,
) -> dict[str, Any]:
    """Baseline3：块内叶子中位数 + issues 投票（评语由汇总 Agent 填写）。"""
    result = copy.deepcopy(template_level)
    for sk in leaf_keys_in_level(template_level):
        leaves = [blk.get(sk, {}) for blk in agent_level_blocks if isinstance(blk.get(sk), dict)]
        if not leaves:
            continue
        result[sk] = copy.deepcopy(template_level.get(sk, {"score": None, "comment": None, "issues": []}))
        result[sk]["score"] = median_score([lv.get("score") for lv in leaves])
        result[sk]["issues"] = voted_issues(leaves, min_votes=min_issue_votes)
        result[sk]["comment"] = None
    return result


def fallback_level_block(
    agent_level_blocks: list[dict[str, Any]],
    template_level: dict[str, Any],
    *,
    min_issue_votes: int = 2,
) -> dict[str, Any]:
    """单块 B3 式聚合。"""
    result = copy.deepcopy(template_level)
    for sk in leaf_keys_in_level(template_level):
        leaves = [blk.get(sk, {}) for blk in agent_level_blocks if isinstance(blk.get(sk), dict)]
        if not leaves:
            continue
        result[sk] = copy.deepcopy(template_level.get(sk, {"score": None, "comment": None}))
        result[sk]["score"] = median_score([lv.get("score") for lv in leaves])
        result[sk]["issues"] = voted_issues(leaves, min_votes=min_issue_votes)
        comments = [str(lv.get("comment") or "") for lv in leaves if lv.get("comment")]
        result[sk]["comment"] = comments[0] if comments else None
    return result