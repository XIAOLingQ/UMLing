from __future__ import annotations

import copy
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
_LEVEL_KEY = re.compile(r"^(?:CC|UC|SC)\d+$")
_LEVEL_PREFIX = re.compile(r"^((?:CC|UC|SC)\d+)\.\d+$")


def normalize_metric_payload(
    parsed: Any,
    template_metric: dict[str, Any],
) -> dict[str, Any]:
    """兼容 Judge/辩论返回 metric 外包、扁平叶子等常见格式。"""
    if not isinstance(parsed, dict):
        return {}
    data: dict[str, Any] = parsed
    for _ in range(4):
        if "metric" in data and isinstance(data["metric"], dict):
            data = data["metric"]
            continue
        for wrap in ("evaluation", "final_metric", "result", "data", "output"):
            if wrap in data and isinstance(data[wrap], dict) and len(data) == 1:
                data = data[wrap]
                break
        else:
            break

    level_keys = set(sr.iter_first_level_keys(template_metric))
    if level_keys & set(data.keys()):
        return data

    nested: dict[str, Any] = {}
    for k, v in data.items():
        if _LEAF_KEY.match(k) and isinstance(v, dict):
            m = _LEVEL_PREFIX.match(k)
            if m:
                nested.setdefault(m.group(1), {})[k] = v
    if nested:
        return nested

    if _LEAF_KEY.match(next(iter(data.keys()), "")):
        return nested
    return data


def count_scored_leaves(metric_tree: dict[str, Any]) -> int:
    n = 0
    for leaf in flatten_leaves(metric_tree).values():
        if isinstance(leaf, dict) and leaf.get("score") is not None:
            n += 1
    return n


def apply_metric_tree(
    target: dict[str, Any],
    template_metric: dict[str, Any],
    payload: dict[str, Any],
) -> None:
    payload = normalize_metric_payload(payload, template_metric)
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


def merge_llm_metric_onto(
    base_record: dict[str, Any],
    template: dict[str, Any],
    llm_payload: dict[str, Any],
) -> dict[str, Any]:
    """在 base_record 已有 metric 上合并 LLM 输出；合并失败则保留 base。"""
    out = copy.deepcopy(base_record)
    metric = copy.deepcopy(out.get("metric") or template["metric"])
    before = count_scored_leaves(metric)
    apply_metric_tree(metric, template["metric"], llm_payload)
    after = count_scored_leaves(metric)
    if after == 0 and before > 0:
        metric = copy.deepcopy(base_record.get("metric") or template["metric"])
    out["metric"] = metric
    s, t = sr.sum_metric_scores(metric)
    out["score"] = str(s)
    out["total"] = str(t)
    return out