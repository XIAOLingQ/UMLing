from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "baseline_common"))

from llm import call_json
from prompts import SUMMARY_SYSTEM


def summarize_level_comments(
    *,
    level_key: str,
    level_rubric: dict[str, Any],
    agent_level_blocks: list[dict[str, Any]],
    issues_by_leaf: dict[str, list[str]],
) -> tuple[dict[str, Any], dict[str, int]]:
    user = f"""Baseline3：分数已取中位数，issues 为至少 2/3 Agent 认可的项。请仅根据投票保留的错误写汇总 comment。

一级指标：{level_key} ({level_rubric.get("name", "")})

## 各 Agent 该块评价
{json.dumps(agent_level_blocks, ensure_ascii=False, indent=2)}

## 投票通过的错误
{json.dumps(issues_by_leaf, ensure_ascii=False, indent=2)}

输出 JSON：键为叶子名，值为 {{"comment": "..."}}。
"""
    return call_json(system_prompt=SUMMARY_SYSTEM, user_content=user)