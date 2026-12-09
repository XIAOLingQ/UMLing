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
from metric_utils import agents_agree
from util_parsemdj_main import parse_mdj
import score_runner as sr

from config import COLLABORATION_MODE, ISSUE_VOTE_MIN, MAX_CONSENSUS_ROUNDS, NUM_AGENTS
from consensus import revise_consensus_round
from vote_fallback import fallback_majority_vote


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
        "max_rounds": MAX_CONSENSUS_ROUNDS,
        "early_stop": False,
        "fallback_vote": False,
    }
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}

    states, u0 = run_three_independent(
        item=item, cfg=cfg, full_rubric=full_rubric, template=template, num_agents=NUM_AGENTS
    )
    _merge_usage(usage, u0)

    mdj = sr.resolve_mdj_path(item["path"])
    uml_json = parse_mdj(mdj, cfg.diagram_type)[0]

    if agents_agree([s["metric"] for s in states], score_tolerance=0):
        meta["early_stop"] = True
        meta["stopped_at_round"] = 0
        final_metric = states[0]["metric"]
    else:
        for r in range(1, MAX_CONSENSUS_ROUNDS + 1):
            nxt = []
            for i in range(NUM_AGENTS):
                revised, u = revise_consensus_round(
                    agent_index=i,
                    system_prompt=cfg.system_prompt,
                    requirement=cfg.requirement,
                    diagram_type=cfg.diagram_type,
                    uml_json=uml_json,
                    full_rubric=full_rubric,
                    template=template,
                    all_metrics=states,
                    round_index=r,
                )
                _merge_usage(usage, u)
                nxt.append(revised)
            states = nxt
            if agents_agree([s["metric"] for s in states], score_tolerance=0):
                meta["early_stop"] = True
                meta["stopped_at_round"] = r
                break

        if agents_agree([s["metric"] for s in states], score_tolerance=0):
            final_metric = states[0]["metric"]
        else:
            meta["fallback_vote"] = True
            final_metric = fallback_majority_vote(
                [s["metric"] for s in states],
                template["metric"],
                min_issue_votes=ISSUE_VOTE_MIN,
            )

    final = copy.deepcopy(template)
    final["name"] = item["name"]
    final["path"] = item["path"]
    final["metric"] = copy.deepcopy(final_metric)
    s, tot = sr.sum_metric_scores(final["metric"])
    final["score"] = str(s)
    final["total"] = str(tot)
    final["token_usage"] = usage
    final["inference_seconds"] = round(time.perf_counter() - t0, 3)
    return final, meta