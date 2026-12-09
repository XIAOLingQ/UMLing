"""三路线独立评分共用的单 Agent 按块打分（无协作业务）。"""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path
from typing import Any

from llm import call_json
from prompts import AGENT_ROLES

_ROOT = Path(__file__).resolve().parents[1]
_PARSE_DIR = _ROOT / "utils" / "pase_mdj_2_json"
_DS = _ROOT / "basemodel" / "deepseek"
if str(_PARSE_DIR) not in sys.path:
    sys.path.insert(0, str(_PARSE_DIR))
if str(_DS) not in sys.path:
    sys.path.insert(0, str(_DS))

from util_parsemdj_main import parse_mdj  # noqa: E402

import score_runner as sr  # noqa: E402

_LEAF_KEY = re.compile(r"^(?:CC|UC|SC)\d+\.\d+$")


def _merge_usage(acc: dict[str, int], delta: dict[str, int]) -> None:
    for k in ("prompt_tokens", "completion_tokens", "total_tokens", "api_calls"):
        acc[k] = acc.get(k, 0) + int(delta.get(k, 0) or 0)


def build_level_prompt_with_issues(
    *,
    requirement: str,
    diagram_type: str,
    level_key: str,
    level_rubric: dict[str, Any],
    uml_json: dict[str, Any],
) -> str:
    sub_keys = [k for k in level_rubric if _LEAF_KEY.match(k)]
    example = {
        k: {"score": 0, "comment": "简要理由", "issues": ["具体错误描述"]}
        for k in sub_keys
    }
    base = sr.build_user_prompt(
        requirement=requirement,
        diagram_type=diagram_type,
        level_key=level_key,
        level_rubric=level_rubric,
        uml_json=uml_json,
    )
    return base + f"""

## 额外要求（错误集合）
1. 每个叶子指标除 score、comment 外，必须包含 issues：字符串数组；若无错误则填 []。
2. 示例：{json.dumps(example, ensure_ascii=False)}
"""


def score_level_block(
    *,
    agent_index: int,
    system_prompt: str,
    requirement: str,
    diagram_type: str,
    level_key: str,
    level_rubric: dict[str, Any],
    uml_json: dict[str, Any],
    conversation: list[dict[str, str]],
) -> tuple[dict[str, Any], dict[str, int]]:
    role = AGENT_ROLES[agent_index % len(AGENT_ROLES)]
    sys = f"{system_prompt}\n你的角色：{role}"
    user = build_level_prompt_with_issues(
        requirement=requirement,
        diagram_type=diagram_type,
        level_key=level_key,
        level_rubric=level_rubric,
        uml_json=uml_json,
    )
    parsed, usage = call_json(
        system_prompt=sys,
        user_content=user,
        extra_messages=list(conversation),
    )
    conversation.append({"role": "user", "content": user})
    conversation.append({"role": "assistant", "content": json.dumps(parsed, ensure_ascii=False)})
    return parsed, usage


def score_full_item_independent(
    *,
    item: dict[str, Any],
    cfg: Any,
    full_rubric: dict[str, Any],
    template: dict[str, Any],
    agent_index: int,
    system_prompt: str,
) -> dict[str, Any]:
    mdj_path = sr.resolve_mdj_path(item["path"])
    diagrams = parse_mdj(mdj_path, cfg.diagram_type)
    if not diagrams:
        raise FileNotFoundError(f"{mdj_path} 中无 {cfg.diagram_type!r} 图")
    uml_json = diagrams[0]

    result = copy.deepcopy(template)
    result["name"] = item["name"]
    result["path"] = item["path"]
    result["agent_index"] = agent_index

    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}
    conversation: list[dict[str, str]] = []
    for level_key in sr.iter_first_level_keys(template["metric"]):
        level_rubric = sr.rubric_for_level(full_rubric, level_key)
        level_payload, call_usage = score_level_block(
            agent_index=agent_index,
            system_prompt=system_prompt,
            requirement=cfg.requirement,
            diagram_type=cfg.diagram_type,
            level_key=level_key,
            level_rubric=level_rubric,
            uml_json=uml_json,
            conversation=conversation,
        )
        sr.apply_level_result(result["metric"], level_key, level_payload, template["metric"][level_key])
        _merge_usage(usage, call_usage)
        bucket = result["metric"][level_key]
        for sk in template["metric"][level_key]:
            if _LEAF_KEY.match(sk) and sk in level_payload and isinstance(level_payload[sk], dict):
                iss = level_payload[sk].get("issues")
                bucket[sk]["issues"] = iss if isinstance(iss, list) else []

    s, t = sr.sum_metric_scores(result["metric"])
    result["score"] = str(s)
    result["total"] = str(t)
    result["token_usage"] = usage
    return result


def run_three_independent(
    *,
    item: dict[str, Any],
    cfg: Any,
    full_rubric: dict[str, Any],
    template: dict[str, Any],
    num_agents: int = 3,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}
    agents: list[dict[str, Any]] = []
    for i in range(num_agents):
        scored = score_full_item_independent(
            item=item,
            cfg=cfg,
            full_rubric=full_rubric,
            template=template,
            agent_index=i,
            system_prompt=cfg.system_prompt,
        )
        _merge_usage(usage, scored.get("token_usage", {}))
        agents.append(scored)
    return agents, usage