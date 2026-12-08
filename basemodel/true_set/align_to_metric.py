"""按 temp_metric 标准裁剪真集 metric，并重新计算 score / total。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_BASE = Path(__file__).resolve().parents[1]
_METRIC_DIR = _BASE / "temp_metric"
_TRUE_SET_DIR = _BASE / "true_set"

_LEVEL_KEY = re.compile(r"^(?:CC|UC|SC)\d+$")
_LEAF_KEY = re.compile(r"^(?:CC|UC|SC)\d+\.\d+$")

_JOBS = (
    ("class.json", "total-class-low.json"),
    ("sequence.json", "total-sequence-low.json"),
    ("usecase.json", "total-usecase-low.json"),
)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def metric_skeleton(rubric: dict[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    skeleton: dict[str, dict[str, dict[str, Any]]] = {}
    for level_key, level in rubric.items():
        if not _LEVEL_KEY.match(level_key) or not isinstance(level, dict):
            continue
        bucket: dict[str, dict[str, Any]] = {}
        for sub_key in level:
            if _LEAF_KEY.match(sub_key):
                bucket[sub_key] = {"score": None, "comment": None}
        skeleton[level_key] = bucket
    return skeleton


def _leaf_value(
    old_metric: dict[str, Any], level_key: str, leaf_key: str
) -> dict[str, Any] | None:
    level = old_metric.get(level_key)
    if not isinstance(level, dict):
        level = {}
    if leaf_key in level and isinstance(level[leaf_key], dict):
        return level[leaf_key]
    if level_key == "SC4" and leaf_key == "SC5.1":
        alt = level.get("SC4.1")
        if isinstance(alt, dict):
            return alt
    return None


def align_metric(old_metric: dict[str, Any], skeleton: dict[str, Any]) -> dict[str, Any]:
    aligned: dict[str, Any] = {}
    for level_key, leaves in skeleton.items():
        aligned[level_key] = {}
        for leaf_key in leaves:
            src = _leaf_value(old_metric, level_key, leaf_key)
            if src is None:
                aligned[level_key][leaf_key] = {"score": None, "comment": None}
            else:
                aligned[level_key][leaf_key] = {
                    "score": src.get("score"),
                    "comment": src.get("comment"),
                }
    return aligned


def sum_scores(metric_tree: dict[str, Any], max_per_leaf: int = 10) -> tuple[int, int]:
    score_sum = 0
    total_sum = 0

    def walk(node: dict[str, Any]) -> None:
        nonlocal score_sum, total_sum
        for k, v in node.items():
            if isinstance(v, dict) and _LEAF_KEY.match(k):
                s = v.get("score")
                if s is not None:
                    score_sum += int(s)
                    total_sum += max_per_leaf
            elif isinstance(v, dict):
                walk(v)

    walk(metric_tree)
    return score_sum, total_sum


def old_leaf_keys(metric_tree: dict[str, Any]) -> set[str]:
    keys: set[str] = set()

    def walk(node: dict[str, Any], prefix: str = "") -> None:
        for k, v in node.items():
            if isinstance(v, dict) and _LEAF_KEY.match(k):
                keys.add(f"{prefix}{k}" if not prefix else f"{prefix}.{k}" if "." not in k else k)
            elif isinstance(v, dict) and _LEVEL_KEY.match(k):
                for sk, sv in v.items():
                    if isinstance(sv, dict) and _LEAF_KEY.match(sk):
                        keys.add(f"{k}.{sk}")

    for lk, lv in metric_tree.items():
        if isinstance(lv, dict) and _LEVEL_KEY.match(lk):
            for sk in lv:
                if _LEAF_KEY.match(sk):
                    keys.add(f"{lk}.{sk}")
    return keys


def rubric_leaf_keys(skeleton: dict[str, Any]) -> set[str]:
    out: set[str] = set()
    for lk, lv in skeleton.items():
        for sk in lv:
            out.add(f"{lk}.{sk}")
    return out


def align_dataset(rubric_path: Path, dataset_path: Path) -> dict[str, Any]:
    rubric = load_json(rubric_path)
    data = load_json(dataset_path)
    skeleton = metric_skeleton(rubric)
    rub_leaves = rubric_leaf_keys(skeleton)

    stats = {"items": len(data), "removed_leaves": set(), "score_changes": 0}

    for item in data:
        old_metric = item.get("metric") or {}
        removed = old_leaf_keys(old_metric) - rub_leaves
        stats["removed_leaves"].update(removed)

        old_score = item.get("score")
        item["metric"] = align_metric(old_metric, skeleton)
        s, t = sum_scores(item["metric"])
        item["score"] = str(s)
        item["total"] = str(t)
        if str(old_score) != item["score"]:
            stats["score_changes"] += 1

    dataset_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    stats["removed_leaves"] = sorted(stats["removed_leaves"])
    return stats


def main() -> None:
    for metric_name, dataset_name in _JOBS:
        rubric_path = _METRIC_DIR / metric_name
        dataset_path = _TRUE_SET_DIR / dataset_name
        stats = align_dataset(rubric_path, dataset_path)
        print(f"=== {dataset_name} ===")
        print(f"  条目数: {stats['items']}")
        print(f"  更新 score 的条目: {stats['score_changes']}")
        print(f"  剔除的指标 ({len(stats['removed_leaves'])}):")
        for k in stats["removed_leaves"]:
            print(f"    - {k}")


if __name__ == "__main__":
    main()