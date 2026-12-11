"""Baseline 5：按一级指标块协商。"""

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

from level_blocks import leaf_keys_in_level, merge_block_payload
from llm import call_json
from prompts import AGENT_ROLES, CONSENSUS_SYSTEM
import score_runner as sr


def _leaf_example(template_level: dict[str, Any]) -> str:
    keys = leaf_keys_in_level(template_level)
    ex = {k: {"score": 0, "comment": "理由", "issues": []} for k in keys}
    return json.dumps(ex, ensure_ascii=False)


def revise_block_consensus_round(
    *,
    agent_index: int,
    system_prompt: str,
    requirement: str,
    diagram_type: str,
    uml_json: dict[str, Any],
    level_key: str,
    level_rubric: dict[str, Any],
    template_level: dict[str, Any],
    all_blocks: list[dict[str, Any]],
    round_index: int,
) -> tuple[dict[str, Any], dict[str, int]]:
    sys = f"{CONSENSUS_SYSTEM}\n{system_prompt}\n你的角色：{AGENT_ROLES[agent_index % len(AGENT_ROLES)]}"
    user = f"""第 {round_index} 轮协商：仅针对一级指标块「{level_key}」，与全体 Agent 该块评价趋于一致。

## 需求
{requirement.strip() or "（未提供）"}

## 图类型 {diagram_type}

## 学生 UML
{json.dumps(uml_json, ensure_ascii=False, indent=2)}

## 全体 Agent 当前该块评价
{json.dumps(all_blocks, ensure_ascii=False, indent=2)}

## 本块标准
{json.dumps(level_rubric, ensure_ascii=False, indent=2)}

只输出本块 JSON，示例：{_leaf_example(template_level)}
"""
    parsed, usage = call_json(system_prompt=sys, user_content=user)
    base = all_blocks[agent_index]
    merged = merge_block_payload(base, template_level, parsed, level_key)
    return merged, usage