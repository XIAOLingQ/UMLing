"""实验批处理循环（无协作业务，仅断点续跑与写结果）。"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_DS = _ROOT / "basemodel" / "deepseek"
if str(_DS) not in sys.path:
    sys.path.insert(0, str(_DS))

import score_runner as sr  # noqa: E402


def run_experiment_batch(
    cfg: Any,
    *,
    collaboration_mode: str,
    score_one: Callable[[dict[str, Any], dict[str, Any], dict[str, Any]], tuple[dict[str, Any], dict[str, Any]]],
    max_items: int | None = None,
) -> dict[str, float | None]:
    out_root = cfg.output_path.parent
    out_root.mkdir(parents=True, exist_ok=True)

    if cfg.resume_snapshot_path is not None:
        snapshot_path = cfg.resume_snapshot_path.resolve()
        results, experiment_time = sr.load_resume_snapshot(snapshot_path, expected_name=cfg.name)
        done_names = {x["name"] for x in results if x.get("name")}
    else:
        started = datetime.now()
        experiment_time = started.strftime("%Y-%m-%d %H:%M:%S")
        snapshot_path = out_root / f"{cfg.name}_{started.strftime('%Y%m%d_%H%M%S')}.json"
        existing: list[dict[str, Any]] = []
        if cfg.output_path.is_file():
            raw = sr.load_json(cfg.output_path)
            existing = raw if isinstance(raw, list) else []
        done_names = {x["name"] for x in existing if x.get("name")}
        results = list(existing)

    full_rubric = sr.load_json(cfg.metric_path)
    template = sr.load_output_template(cfg, full_rubric)  # type: ignore[arg-type]
    true_list = sr.load_json(cfg.calculate_path)
    true_by_name = {item["name"]: item for item in true_list}
    rubric_leaves = set(sr.iter_leaf_metric_keys(full_rubric))
    items = sr.load_json(cfg.input_uml_path)
    if max_items is not None:
        items = items[:max_items]

    job_start = time.perf_counter()

    def persist() -> dict[str, float | None]:
        for rec in results:
            sr.attach_item_metrics(rec, true_by_name, rubric_leaves)
        y_true, y_pred = sr.collect_leaf_pairs(results, true_list, rubric_leaves)
        summary = sr.compute_mae_mse_kappa(y_true, y_pred)
        cfg.output_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        payload = {
            "name": cfg.name,
            "experiment_time": experiment_time,
            "collaboration_mode": collaboration_mode,
            "MAE": summary["MAE"],
            "MSE": summary["MSE"],
            "Kappa": summary["Kappa"],
            "token_usage": sr._sum_records_token_usage(results),
            "timing": sr._summarize_inference_timing(
                results,
                run_wall_seconds=time.perf_counter() - job_start,
            ),
            "records": results,
        }
        snapshot_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return summary

    for item in items:
        if item["name"] in done_names:
            continue
        print(f"[{collaboration_mode}/{cfg.name}] {item['name']} …", flush=True)
        scored, meta = score_one(item, full_rubric, template)
        scored["collaboration_meta"] = meta
        sr.attach_item_metrics(scored, true_by_name, rubric_leaves)
        results.append(scored)
        persist()
        done_names.add(item["name"])
        print(
            f"  MAE={scored.get('MAE')}  time={scored.get('inference_seconds')}s",
            flush=True,
        )

    metrics = persist()
    print(f"[{collaboration_mode}] MAE={metrics['MAE']} MSE={metrics['MSE']} Kappa={metrics['Kappa']}")
    print(f"写入 {cfg.output_path}  快照 {snapshot_path}")
    return metrics