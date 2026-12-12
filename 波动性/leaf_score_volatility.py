#!/usr/bin/env python3
"""多次实验快照：按学生对齐，对每个叶子 score 计算方差与 MAD（均值绝对偏差）。

用法:
  python leaf_score_volatility.py --pred a.json b.json c.json --out report.json
  python leaf_score_volatility.py --pred-glob "basemodel/deepseek/output/class_20261211_*.json"

同一批 --pred 须为同一图类型（顶层 name: class / usecase / sequence）。图类型不同会自动分组分别输出。
叶子 score 为 null 的 run 不参与该 (学生, 叶子) 的统计；至少 2 个有效数值才给出方差/MAD。
方差为样本方差（ddof=1）；MAD = mean(|x_i - mean(x)|)。

总指标（写入 volatility_index，便于论文一张表一个数）：
  ScoreMAD — 所有「学生×叶子」重复 MAD 的算术平均（推荐主指标）
  ScoreVar — 同上位置的方差算术平均
  TotalMAD — 每个学生卷面总分（JSON score 字段）跨 K 次重复的 MAD，再对学生平均
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

UMLING_ROOT = Path(__file__).resolve().parents[1]
_SCORE_RUNNER_DIR = UMLING_ROOT / "basemodel" / "deepseek"
_METRIC_DIR = UMLING_ROOT / "basemodel" / "temp_metric"

if str(_SCORE_RUNNER_DIR) not in sys.path:
    sys.path.insert(0, str(_SCORE_RUNNER_DIR))

import score_runner as sr  # noqa: E402

_DIAGRAM_TO_RUBRIC = {
    "class": _METRIC_DIR / "class.json",
    "usecase": _METRIC_DIR / "usecase.json",
    "sequence": _METRIC_DIR / "sequence.json",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def extract_records(pred_raw: dict | list) -> tuple[list[dict], dict | None, str | None]:
    if isinstance(pred_raw, dict) and isinstance(pred_raw.get("records"), list):
        name = pred_raw.get("name")
        return list(pred_raw["records"]), pred_raw, name if isinstance(name, str) else None
    if isinstance(pred_raw, list):
        return list(pred_raw), None, None
    raise ValueError(f"{pred_raw}: 须为 {{records: [...]}} 或 record 列表")


def raw_leaf_score(metric_tree: dict[str, Any], leaf: str) -> float | None:
    leaves = sr._flatten_leaves(metric_tree)
    node = leaves.get(leaf)
    if not isinstance(node, dict):
        return None
    raw = node.get("score")
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def variance_and_mad(values: list[float]) -> tuple[float | None, float | None, float | None]:
    """返回 (sample_variance, mad_from_mean, mean)。"""
    n = len(values)
    if n < 2:
        m = values[0] if n == 1 else None
        return None, None, m
    mean = statistics.fmean(values)
    var = statistics.variance(values)
    mad = statistics.fmean(abs(x - mean) for x in values)
    return var, mad, mean


def collect_pred_paths(args: argparse.Namespace) -> list[Path]:
    paths: list[Path] = []
    for p in args.pred or []:
        paths.append(p.resolve())
    for pattern in args.pred_glob or []:
        root = Path(".")
        paths.extend(sorted(root.glob(pattern)))
    seen: set[Path] = set()
    out: list[Path] = []
    for p in paths:
        rp = p.resolve()
        if rp not in seen and rp.is_file():
            seen.add(rp)
            out.append(rp)
    if not out:
        raise SystemExit("未找到任何输入 JSON，请指定 --pred 或 --pred-glob")
    return out


def group_files_by_diagram(paths: list[Path]) -> dict[str, list[Path]]:
    groups: dict[str, list[Path]] = defaultdict(list)
    for path in paths:
        raw = load_json(path)
        _, envelope, name = extract_records(raw)
        key = name or envelope.get("name") if isinstance(envelope, dict) else None
        if not isinstance(key, str) or key not in _DIAGRAM_TO_RUBRIC:
            key = "_unknown"
        groups[key].append(path)
    return dict(groups)


def analyze_group(
    diagram: str,
    paths: list[Path],
    *,
    min_runs: int,
) -> dict[str, Any]:
    rubric_path = _DIAGRAM_TO_RUBRIC.get(diagram)
    rubric_leaf_keys: list[str] = []
    if rubric_path and rubric_path.is_file():
        rubric = load_json(rubric_path)
        rubric_leaf_keys = sorted(set(sr.iter_leaf_metric_keys(rubric)))
    else:
        rubric_path = None

    # run_index -> name -> record
    runs: list[dict[str, dict]] = []
    run_labels: list[str] = []
    for path in paths:
        records, envelope, _ = extract_records(load_json(path))
        by_name = {r["name"]: r for r in records if r.get("name")}
        runs.append(by_name)
        run_labels.append(path.name)

    all_names = set()
    for by_name in runs:
        all_names.update(by_name.keys())
    common_names = set.intersection(*(set(r.keys()) for r in runs)) if runs else set()

    # collect leaf keys from data if no rubric
    leaf_keys = list(rubric_leaf_keys)
    if not leaf_keys:
        found: set[str] = set()
        for by_name in runs:
            for rec in by_name.values():
                found.update(sr._flatten_leaves(rec.get("metric", {})).keys())
        leaf_keys = sorted(found)

    per_student_leaf: dict[str, dict[str, Any]] = {}
    by_leaf_agg: dict[str, list[float]] = defaultdict(list)
    by_leaf_mad: dict[str, list[float]] = defaultdict(list)

    for name in sorted(common_names):
        per_student_leaf[name] = {}
        for leaf in leaf_keys:
            scores: list[float] = []
            per_run: dict[str, float | None] = {}
            for label, by_name in zip(run_labels, runs):
                rec = by_name[name]
                s = raw_leaf_score(rec.get("metric", {}), leaf)
                per_run[label] = s
                if s is not None:
                    scores.append(s)
            if len(scores) < min_runs:
                per_student_leaf[name][leaf] = {
                    "n_numeric": len(scores),
                    "scores_by_run": per_run,
                    "variance": None,
                    "mad": None,
                    "mean": scores[0] if len(scores) == 1 else None,
                }
                continue
            var, mad, mean = variance_and_mad(scores)
            per_student_leaf[name][leaf] = {
                "n_numeric": len(scores),
                "scores_by_run": per_run,
                "variance": var,
                "mad": mad,
                "mean": mean,
            }
            if var is not None:
                by_leaf_agg[leaf].append(var)
            if mad is not None:
                by_leaf_mad[leaf].append(mad)

    leaf_summary: dict[str, Any] = {}
    for leaf in leaf_keys:
        vars_ = by_leaf_agg.get(leaf, [])
        mads_ = by_leaf_mad.get(leaf, [])
        leaf_summary[leaf] = {
            "n_students_with_volatility": len(vars_),
            "mean_variance": statistics.fmean(vars_) if vars_ else None,
            "median_variance": statistics.median(vars_) if vars_ else None,
            "mean_mad": statistics.fmean(mads_) if mads_ else None,
            "median_mad": statistics.median(mads_) if mads_ else None,
            "max_variance": max(vars_) if vars_ else None,
            "max_mad": max(mads_) if mads_ else None,
        }

    all_vars = [v for vals in by_leaf_agg.values() for v in vals]
    all_mads = [v for vals in by_leaf_mad.values() for v in vals]

    per_student_leaf_mad: list[float] = []
    for name, leaves in per_student_leaf.items():
        mads = [lv["mad"] for lv in leaves.values() if lv.get("mad") is not None]
        if mads:
            per_student_leaf_mad.append(statistics.fmean(mads))

    total_score_vars: list[float] = []
    total_score_mads: list[float] = []
    per_student_total: dict[str, Any] = {}
    for name in sorted(common_names):
        totals: list[float] = []
        per_run_total: dict[str, float | None] = {}
        for label, by_name in zip(run_labels, runs):
            rec = by_name[name]
            raw = rec.get("score")
            try:
                t = float(raw) if raw is not None else None
            except (TypeError, ValueError):
                t = None
            per_run_total[label] = t
            if t is not None:
                totals.append(t)
        var_t, mad_t, mean_t = variance_and_mad(totals) if len(totals) >= min_runs else (None, None, None)
        per_student_total[name] = {
            "scores_by_run": per_run_total,
            "variance": var_t,
            "mad": mad_t,
            "mean": mean_t,
        }
        if var_t is not None:
            total_score_vars.append(var_t)
        if mad_t is not None:
            total_score_mads.append(mad_t)

    mean_var = statistics.fmean(all_vars) if all_vars else None
    mean_mad = statistics.fmean(all_mads) if all_mads else None
    mean_total_mad = statistics.fmean(total_score_mads) if total_score_mads else None
    mean_total_var = statistics.fmean(total_score_vars) if total_score_vars else None

    volatility_index = {
        "n_runs": len(paths),
        "leaf_level": {
            "ScoreVar": mean_var,
            "ScoreMAD": mean_mad,
            "sqrt_ScoreVar": math.sqrt(mean_var) if mean_var is not None and mean_var >= 0 else None,
            "n_student_leaf_pairs": len(all_vars),
            "mean_leaf_mad_per_student": statistics.fmean(per_student_leaf_mad)
            if per_student_leaf_mad
            else None,
        },
        "total_score_level": {
            "TotalVar": mean_total_var,
            "TotalMAD": mean_total_mad,
            "n_students": len(total_score_mads),
        },
        "headline": {
            "metric": "ScoreMAD",
            "value": mean_mad,
            "description": "K 次重复下，所有可统计的学生×叶子打分的平均绝对偏差（分制 0–10）",
        },
        "alternate_headline": {
            "metric": "TotalMAD",
            "value": mean_total_mad,
            "description": "K 次重复下，学生卷面总分（score 字段）波动的平均 MAD",
        },
    }

    return {
        "diagram": diagram,
        "rubric": str(rubric_path) if rubric_path else None,
        "input_files": [str(p) for p in paths],
        "n_runs": len(paths),
        "run_labels": run_labels,
        "n_students_union": len(all_names),
        "n_students_intersection": len(common_names),
        "students_only_in_some_runs": sorted(all_names - common_names),
        "volatility_index": volatility_index,
        "leaf_summary": leaf_summary,
        "macro": {
            "mean_variance_over_student_leaves": mean_var,
            "mean_mad_over_student_leaves": mean_mad,
            "n_student_leaf_pairs": len(all_vars),
        },
        "per_student_total_score": per_student_total,
        "per_student": per_student_leaf,
    }


def print_summary(report: dict[str, Any]) -> None:
    diagram = report["diagram"]
    print(f"\n======== {diagram} ========")
    print(f"运行次数: {report['n_runs']}  文件: {', '.join(report['run_labels'])}")
    print(
        f"学生: 交集 {report['n_students_intersection']} / 并集 {report['n_students_union']}"
    )
    if report["students_only_in_some_runs"]:
        miss = report["students_only_in_some_runs"]
        print(f"  未全 run 覆盖 ({len(miss)}): {', '.join(miss[:10])}" + (" ..." if len(miss) > 10 else ""))
    vi = report.get("volatility_index") or {}
    leaf_lv = vi.get("leaf_level") or {}
    tot_lv = vi.get("total_score_level") or {}
    head = vi.get("headline") or {}
    if leaf_lv.get("ScoreMAD") is not None:
        print("\n【总指标】")
        print(
            f"  ScoreMAD = {leaf_lv['ScoreMAD']:.4f}  "
            f"ScoreVar = {leaf_lv.get('ScoreVar'):.4f}  "
            f"(n={leaf_lv.get('n_student_leaf_pairs')} 个学生×叶子对, K={report['n_runs']})"
        )
        if tot_lv.get("TotalMAD") is not None:
            print(
                f"  TotalMAD = {tot_lv['TotalMAD']:.4f}  "
                f"TotalVar = {tot_lv.get('TotalVar'):.4f}  "
                f"(n={tot_lv.get('n_students')} 名学生卷面总分)"
            )
        if head.get("metric"):
            print(f"  → 推荐论文主指标: {head['metric']} = {head['value']:.4f}")
    else:
        print("\n【总指标】无可算波动（每叶子至少需 2 次有效 score）")

    verbose = report.get("_print_leaf_table", False)
    if not verbose:
        return

    print("\n--- 按叶子汇总（跨学生的方差/MAD 再取平均）---")
    rows = sorted(
        report["leaf_summary"].items(),
        key=lambda kv: (kv[1]["mean_variance"] is None, -(kv[1]["mean_variance"] or 0)),
    )
    for leaf, s in rows:
        if s["n_students_with_volatility"] == 0:
            continue
        print(
            f"  {leaf}: n={s['n_students_with_volatility']}  "
            f"mean_var={s['mean_variance']:.4f}  median_var={s['median_variance']:.4f}  "
            f"mean_mad={s['mean_mad']:.4f}  max_var={s['max_variance']:.4f}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="多次实验 JSON：叶子 score 方差与 MAD")
    parser.add_argument("--pred", type=Path, action="append", default=[], help="实验快照，可多次指定")
    parser.add_argument("--pred-glob", action="append", default=[], help="glob，如 basemodel/deepseek/output/class_*.json")
    parser.add_argument(
        "--min-runs",
        type=int,
        default=2,
        help="至少几次有效数值才算方差/MAD（默认 2）",
    )
    parser.add_argument("--out", type=Path, default=None, help="写出完整 JSON 报告")
    parser.add_argument(
        "--diagram",
        choices=("class", "usecase", "sequence"),
        default=None,
        help="强制图类型；默认按各文件顶层 name 自动分组",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="额外打印每个叶子的汇总表",
    )
    args = parser.parse_args()

    paths = collect_pred_paths(args)
    if args.diagram:
        reports = {
            args.diagram: analyze_group(args.diagram, paths, min_runs=args.min_runs),
        }
    else:
        groups = group_files_by_diagram(paths)
        if "_unknown" in groups:
            raise SystemExit(
                "部分文件无法从顶层 name 识别图类型（class/usecase/sequence），请检查或用 --diagram 指定"
            )
        reports = {
            d: analyze_group(d, ps, min_runs=args.min_runs) for d, ps in sorted(groups.items())
        }

    summary_table: dict[str, Any] = {}
    for diagram, rep in reports.items():
        vi = rep.get("volatility_index", {})
        summary_table[diagram] = vi
        if args.verbose:
            rep["_print_leaf_table"] = True

    combined_mads = [
        (d, r["volatility_index"]["leaf_level"]["ScoreMAD"], r["volatility_index"]["leaf_level"]["n_student_leaf_pairs"])
        for d, r in reports.items()
        if r.get("volatility_index", {}).get("leaf_level", {}).get("ScoreMAD") is not None
    ]
    if len(combined_mads) == 1:
        only = combined_mads[0]
        payload_summary = {
            "headline_metric": "ScoreMAD",
            "headline_value": only[1],
            "diagram": only[0],
        }
    elif len(combined_mads) > 1:
        num = sum(m[1] * m[2] for m in combined_mads)
        den = sum(m[2] for m in combined_mads)
        payload_summary = {
            "headline_metric": "ScoreMAD",
            "headline_value": num / den if den else None,
            "description": "class/usecase/sequence 按学生×叶子对数加权的 ScoreMAD",
            "by_diagram": {d: vi.get("headline") for d, vi in summary_table.items()},
        }
    else:
        payload_summary = None

    payload = {
        "volatility_summary": payload_summary,
        "summary_by_diagram": {
            d: rep["volatility_index"] for d, rep in reports.items()
        },
        "reports": reports,
    }

    if payload_summary and payload_summary.get("headline_value") is not None:
        print(
            f"\n★ 写入 JSON 顶层 volatility_summary.headline_value "
            f"({payload_summary.get('headline_metric')}) = {payload_summary['headline_value']:.4f}"
        )

    for rep in reports.values():
        print_summary(rep)

    if args.out:
        out_path = args.out.resolve()
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n已写入: {out_path}")


if __name__ == "__main__":
    main()