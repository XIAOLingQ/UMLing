from __future__ import annotations

import copy
import sys
import time
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "baseline_common"))
_PARSE = _ROOT / "utils" / "pase_mdj_2_json"
_DS = _ROOT / "basemodel" / "deepseek"
sys.path.insert(0, str(_PARSE))
sys.path.insert(0, str(_DS))

from agent_independent import run_three_independent
from level_blocks import agents_agree_on_level, fallback_level_block
from util_parsemdj_main import parse_mdj
import score_runner as sr

from config import COLLABORATION_MODE, ISSUE_VOTE_MIN, MAX_CONSENSUS_ROUNDS, NUM_AGENTS
from consensus import revise_block_consensus_round


def _merge_usage(acc: dict[str, int], delta: dict[str, int]) -> None:
    for k in ("prompt_tokens", "completion_tokens", "total_tokens", "api_calls"):
        acc[k] = acc.get(k, 0) + int(delta.get(k, 0) or 0)


def score_item(
    item: dict[str, Any],
    cfg: Any,
    full_rubric: dict[str, Any],
    template: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    t0 = time.perf_counter()
    meta: dict[str, Any] = {
        "collaboration_mode": COLLABORATION_MODE,
        "num_agents": NUM_AGENTS,
        "max_rounds": MAX_CONSENSUS_ROUNDS,
        "consensus_granularity": "first_level_block",
        "merge_granularity": "first_level_block",
        "fallback_vote": False,
        "fallback_levels": [],
        "early_stop_levels": [],
    }
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}

    states, u0 = run_three_independent(
        item=item, cfg=cfg, full_rubric=full_rubric, template=template, num_agents=NUM_AGENTS
    )
    _merge_usage(usage, u0)

    mdj = sr.resolve_mdj_path(item["path"])
    uml_json = parse_mdj(mdj, cfg.diagram_type)[0]

    final_metric = copy.deepcopy(template["metric"])

    for level_key in sr.iter_first_level_keys(template["metric"]):
        level_rubric = sr.rubric_for_level(full_rubric, level_key)
        template_level = template["metric"][level_key]

        if agents_agree_on_level(states, level_key, score_tolerance=0):
            final_metric[level_key] = copy.deepcopy(states[0]["metric"][level_key])
            meta["early_stop_levels"].append(level_key)
            continue

        blocks = [copy.deepcopy(s["metric"][level_key]) for s in states]
        agreed = False
        for r in range(1, MAX_CONSENSUS_ROUNDS + 1):
            nxt: list[dict[str, Any]] = []
            for i in range(NUM_AGENTS):
                revised, u = revise_block_consensus_round(
                    agent_index=i,
                    system_prompt=cfg.system_prompt,
                    requirement=cfg.requirement,
                    diagram_type=cfg.diagram_type,
                    uml_json=uml_json,
                    level_key=level_key,
                    level_rubric=level_rubric,
                    template_level=template_level,
                    all_blocks=blocks,
                    round_index=r,
                )
                _merge_usage(usage, u)
                nxt.append(revised)
            blocks = nxt
            pseudo = [{"metric": {level_key: b}} for b in blocks]
            if agents_agree_on_level(pseudo, level_key, score_tolerance=0):
                agreed = True
                meta["early_stop_levels"].append(level_key)
                break

        if agreed:
            final_metric[level_key] = copy.deepcopy(blocks[0])
        else:
            meta["fallback_vote"] = True
            meta["fallback_levels"].append(level_key)
            final_metric[level_key] = fallback_level_block(
                blocks,
                template_level,
                min_issue_votes=ISSUE_VOTE_MIN,
            )

    final = copy.deepcopy(template)
    final["name"] = item["name"]
    final["path"] = item["path"]
    final["metric"] = final_metric
    s, tot = sr.sum_metric_scores(final_metric)
    final["score"] = str(s)
    final["total"] = str(tot)
    final["token_usage"] = usage
    final["inference_seconds"] = round(time.perf_counter() - t0, 3)
    meta["early_stop"] = len(meta["early_stop_levels"]) == len(
        list(sr.iter_first_level_keys(template["metric"]))
    )
    return final, meta