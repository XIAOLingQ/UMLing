"""Baseline 2：汇总 Agent（评语并集后的统一表述）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "baseline_common"))

from llm import call_json  # noqa: E402
from prompts import SUMMARY_SYSTEM  # noqa: E402


def summarize_level_comments(
    *,
    level_key: str,
    level_rubric: dict[str, Any],
    agent_level_blocks: list[dict[str, Any]],
    issues_by_leaf: dict[str, list[str]],
) -> tuple[dict[str, Any], dict[str, int]]:
    user = f"""Baseline2：分数已取平均，错误为各 Agent issues 的并集。请只为各叶子生成汇总 comment。

一级指标：{level_key} ({level_rubric.get("name", "")})

## 各 Agent 该块评价
{json.dumps(agent_level_blocks, ensure_ascii=False, indent=2)}

## 并集错误 issues
{json.dumps(issues_by_leaf, ensure_ascii=False, indent=2)}

输出 JSON：键为叶子名，值为 {{"comment": "..."}}，不要改分。
"""
    return call_json(system_prompt=SUMMARY_SYSTEM, user_content=user)