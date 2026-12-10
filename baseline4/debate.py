"""Baseline 4：多轮辩论修订 + Judge 裁决。"""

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
from metric_apply import count_scored_leaves, merge_llm_metric_onto
from prompts import AGENT_ROLES, DEBATE_SYSTEM, JUDGE_SYSTEM
import score_runner as sr


def revise_after_debate_round(
    *,
    agent_index: int,
    system_prompt: str,
    requirement: str,
    diagram_type: str,
    uml_json: dict[str, Any],
    full_rubric: dict[str, Any],
    template: dict[str, Any],
    self_metric: dict[str, Any],
    all_agent_metrics: list[dict[str, Any]],
    round_index: int,
) -> tuple[dict[str, Any], dict[str, int]]:
    sys = f"{DEBATE_SYSTEM}\n{system_prompt}\n你的角色：{AGENT_ROLES[agent_index % len(AGENT_ROLES)]}"
    peers = [
        {"agent": i, "metric": m.get("metric")}
        for i, m in enumerate(all_agent_metrics)
        if i != agent_index
    ]
    user = f"""第 {round_index} 轮：阅读其他 Agent 的评分与理由，修订你的完整评价。

## 题目需求
{requirement.strip() or "（未提供）"}

## 图类型 {diagram_type}

## 学生 UML
{json.dumps(uml_json, ensure_ascii=False, indent=2)}

## 你当前评价
{json.dumps(self_metric.get("metric"), ensure_ascii=False, indent=2)}

## 其他 Agent
{json.dumps(peers, ensure_ascii=False, indent=2)}

## 输出要求
只输出一个 JSON 对象，顶层键必须是 {", ".join(sr.iter_first_level_keys(template["metric"]))}。
每个一级指标下叶子键名如 CC1.1，值为 {{"score": 整数或 null, "comment": 字符串, "issues": []}}。
不要外包一层 "metric"。
"""
    parsed, usage = call_json(system_prompt=sys, user_content=user)
    out = merge_llm_metric_onto(self_metric, template, parsed)
    out["name"] = self_metric.get("name")
    out["path"] = self_metric.get("path")
    out["agent_index"] = agent_index
    return out, usage


def judge_final(
    *,
    requirement: str,
    diagram_type: str,
    uml_json: dict[str, Any],
    template: dict[str, Any],
    agent_metrics: list[dict[str, Any]],
    debate_rounds: int,
) -> tuple[dict[str, Any], dict[str, int]]:
    user = f"""无条件辩论结束，请输出最终唯一 metric。

## 需求
{requirement[:800]}

## 图类型 {diagram_type}

## 辩论轮数 {debate_rounds}

## 三 Agent 终稿
{json.dumps([m.get("metric") for m in agent_metrics], ensure_ascii=False, indent=2)}

## 输出要求
只输出一个 JSON，顶层键为 {", ".join(sr.iter_first_level_keys(template["metric"]))}，结构同上。
不要 markdown，不要 "metric" 外包。
"""
    parsed, usage = call_json(system_prompt=JUDGE_SYSTEM, user_content=user)
    base = copy.deepcopy(agent_metrics[0])
    for cand in agent_metrics:
        if count_scored_leaves(cand.get("metric") or {}) > count_scored_leaves(base.get("metric") or {}):
            base = copy.deepcopy(cand)
    out = merge_llm_metric_onto(base, template, parsed)
    out["name"] = agent_metrics[0].get("name")
    out["path"] = agent_metrics[0].get("path")
    return out, usage