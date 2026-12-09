from __future__ import annotations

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
from util_parsemdj_main import parse_mdj
import score_runner as sr

from config import COLLABORATION_MODE, DEBATE_ROUNDS, NUM_AGENTS
from debate import judge_final, revise_after_debate_round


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
    meta = {
        "collaboration_mode": COLLABORATION_MODE,
        "num_agents": NUM_AGENTS,
        "debate_rounds": DEBATE_ROUNDS,
        "judge_used": True,
    }
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}

    states, u0 = run_three_independent(
        item=item, cfg=cfg, full_rubric=full_rubric, template=template, num_agents=NUM_AGENTS
    )
    _merge_usage(usage, u0)

    mdj = sr.resolve_mdj_path(item["path"])
    uml_json = parse_mdj(mdj, cfg.diagram_type)[0]

    for r in range(1, DEBATE_ROUNDS + 1):
        nxt = []
        for i in range(NUM_AGENTS):
            revised, u = revise_after_debate_round(
                agent_index=i,
                system_prompt=cfg.system_prompt,
                requirement=cfg.requirement,
                diagram_type=cfg.diagram_type,
                uml_json=uml_json,
                full_rubric=full_rubric,
                template=template,
                self_metric=states[i],
                all_agent_metrics=states,
                round_index=r,
            )
            _merge_usage(usage, u)
            nxt.append(revised)
        states = nxt

    final, uj = judge_final(
        requirement=cfg.requirement,
        diagram_type=cfg.diagram_type,
        uml_json=uml_json,
        template=template,
        agent_metrics=states,
        debate_rounds=DEBATE_ROUNDS,
    )
    _merge_usage(usage, uj)
    final["name"] = item["name"]
    final["path"] = item["path"]
    final["token_usage"] = usage
    final["inference_seconds"] = round(time.perf_counter() - t0, 3)
    return final, meta