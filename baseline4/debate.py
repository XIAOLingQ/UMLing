"""Baseline 4：按一级指标块辩论 + 块级 Judge。"""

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

from level_blocks import (
    count_scored_in_block,
    leaf_keys_in_level,
    merge_block_payload,
)
from llm import call_json
from prompts import AGENT_ROLES, DEBATE_SYSTEM, JUDGE_SYSTEM
import score_runner as sr


def _leaf_example(template_level: dict[str, Any]) -> str:
    keys = leaf_keys_in_level(template_level)
    ex = {k: {"score": 0, "comment": "理由", "issues": []} for k in keys}
    return json.dumps(ex, ensure_ascii=False)


def revise_block_debate_round(
    *,
    agent_index: int,
    system_prompt: str,
    requirement: str,
    diagram_type: str,
    uml_json: dict[str, Any],
    level_key: str,
    level_rubric: dict[str, Any],
    template_level: dict[str, Any],
    self_block: dict[str, Any],
    peer_blocks: list[dict[str, Any]],
    round_index: int,
) -> tuple[dict[str, Any], dict[str, int]]:
    sys = f"{DEBATE_SYSTEM}\n{system_prompt}\n你的角色：{AGENT_ROLES[agent_index % len(AGENT_ROLES)]}"
    peers = [
        {"agent": i, "block": peer_blocks[i]}
        for i in range(len(peer_blocks))
        if i != agent_index
    ]
    user = f"""第 {round_index} 轮辩论：仅修订一级指标块「{level_key}」（{level_rubric.get("name", "")}）。

## 题目需求
{requirement.strip() or "（未提供）"}

## 图类型 {diagram_type}

## 学生 UML
{json.dumps(uml_json, ensure_ascii=False, indent=2)}

## 你当前该块评价
{json.dumps(self_block, ensure_ascii=False, indent=2)}

## 其他 Agent 该块评价
{json.dumps(peers, ensure_ascii=False, indent=2)}

## 本块评分标准
{json.dumps(level_rubric, ensure_ascii=False, indent=2)}

只输出本块 JSON（键为叶子如 CC1.1），示例：{_leaf_example(template_level)}
"""
    parsed, usage = call_json(system_prompt=sys, user_content=user)
    merged = merge_block_payload(self_block, template_level, parsed, level_key)
    return merged, usage


def judge_block_final(
    *,
    requirement: str,
    diagram_type: str,
    uml_json: dict[str, Any],
    level_key: str,
    level_rubric: dict[str, Any],
    template_level: dict[str, Any],
    agent_blocks: list[dict[str, Any]],
    debate_rounds: int,
) -> tuple[dict[str, Any], dict[str, int]]:
    user = f"""该一级指标块辩论结束，请输出最终唯一的块评价 JSON。

## 需求摘要
{requirement[:600]}

## 图类型 {diagram_type}

## 学生 UML
{json.dumps(uml_json, ensure_ascii=False, indent=2)}

## 一级指标 {level_key}（{level_rubric.get("name", "")}）

## 辩论轮数 {debate_rounds}

## 三 Agent 该块终稿
{json.dumps(agent_blocks, ensure_ascii=False, indent=2)}

## 本块标准
{json.dumps(level_rubric, ensure_ascii=False, indent=2)}

只输出本块叶子 JSON，示例：{_leaf_example(template_level)}
"""
    parsed, usage = call_json(system_prompt=JUDGE_SYSTEM, user_content=user)
    base = copy.deepcopy(agent_blocks[0])
    for cand in agent_blocks:
        if count_scored_in_block(cand, template_level) > count_scored_in_block(base, template_level):
            base = copy.deepcopy(cand)
    merged = merge_block_payload(base, template_level, parsed, level_key)
    return merged, usage


def run_debate_and_judge_for_level(
    *,
    states: list[dict[str, Any]],
    level_key: str,
    level_rubric: dict[str, Any],
    template_level: dict[str, Any],
    cfg: Any,
    uml_json: dict[str, Any],
    debate_rounds: int,
) -> tuple[dict[str, Any], dict[str, int]]:
    """返回该块最终 dict 与 token 用量。"""
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}

    def _mu(delta: dict[str, int]) -> None:
        for k in usage:
            usage[k] += int(delta.get(k, 0) or 0)

    blocks = [copy.deepcopy(s["metric"][level_key]) for s in states]

    for r in range(1, debate_rounds + 1):
        nxt: list[dict[str, Any]] = []
        for i in range(len(states)):
            revised, u = revise_block_debate_round(
                agent_index=i,
                system_prompt=cfg.system_prompt,
                requirement=cfg.requirement,
                diagram_type=cfg.diagram_type,
                uml_json=uml_json,
                level_key=level_key,
                level_rubric=level_rubric,
                template_level=template_level,
                self_block=blocks[i],
                peer_blocks=blocks,
                round_index=r,
            )
            _mu(u)
            nxt.append(revised)
        blocks = nxt

    final_block, uj = judge_block_final(
        requirement=cfg.requirement,
        diagram_type=cfg.diagram_type,
        uml_json=uml_json,
        level_key=level_key,
        level_rubric=level_rubric,
        template_level=template_level,
        agent_blocks=blocks,
        debate_rounds=debate_rounds,
    )
    _mu(uj)
    return final_block, usage