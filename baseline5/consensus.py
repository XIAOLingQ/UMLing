"""Baseline 5：多轮可见历史评价后的协商更新。"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "baseline_common"))
_DS = _ROOT / "basemodel" / "deepseek"
sys.path.insert(0, str(_DS))

from llm import call_json
from metric_apply import apply_metric_tree
from prompts import AGENT_ROLES, CONSENSUS_SYSTEM
import score_runner as sr


def revise_consensus_round(
    *,
    agent_index: int,
    system_prompt: str,
    requirement: str,
    diagram_type: str,
    uml_json: dict[str, Any],
    full_rubric: dict[str, Any],
    template: dict[str, Any],
    all_metrics: list[dict[str, Any]],
    round_index: int,
) -> tuple[dict[str, Any], dict[str, int]]:
    sys = f"{CONSENSUS_SYSTEM}\n{system_prompt}\n你的角色：{AGENT_ROLES[agent_index % len(AGENT_ROLES)]}"
    user = f"""第 {round_index} 轮协商：可见所有 Agent 历史评价，请更新你的 metric 以求一致。

## 需求
{requirement.strip() or "（未提供）"}

## 图类型 {diagram_type}

## UML
{json.dumps(uml_json, ensure_ascii=False, indent=2)}

## 全体 Agent 当前评价
{json.dumps([m.get("metric") for m in all_metrics], ensure_ascii=False, indent=2)}

## 评分标准
{json.dumps(full_rubric, ensure_ascii=False, indent=2)}

只输出完整 metric JSON。
"""
    parsed, usage = call_json(system_prompt=sys, user_content=user)
    base = all_metrics[agent_index]
    out = copy.deepcopy(template)
    out["name"] = base.get("name")
    out["path"] = base.get("path")
    out["agent_index"] = agent_index
    apply_metric_tree(out["metric"], template["metric"], parsed)
    s, t = sr.sum_metric_scores(out["metric"])
    out["score"] = str(s)
    out["total"] = str(t)
    return out, usage