#!/usr/bin/env python3
# cd E:\UMLing
# python recalc_metrics.py --pred E:\UMLing\baseline5\output\baseline5_class_20261210_093019.json --true E:\UMLing\basemodel\true_set\total-class-low.json

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
_SCORE_RUNNER_DIR = ROOT / "basemodel" / "deepseek"
_METRIC_DIR = ROOT / "basemodel" / "temp_metric"

if str(_SCORE_RUNNER_DIR) not in sys.path:
    sys.path.insert(0, str(_SCORE_RUNNER_DIR))

import score_runner as sr  # noqa: E402

_DIAGRAM_TO_RUBRIC = {
    "class": _METRIC_DIR / "class.json",
    "usecase": _METRIC_DIR / "usecase.json",
    "sequence": _METRIC_DIR / "sequence.json",
}


def load_json(path: Path) -> dict | list:
    return json.loads(path.read_text(encoding="utf-8"))


def extract_records(pred_raw: dict | list) -> tuple[list[dict], dict | None]:
    if isinstance(pred_raw, dict) and isinstance(pred_raw.get("records"), list):
        return list(pred_raw["records"]), pred_raw
    if isinstance(pred_raw, list):
        return list(pred_raw), None
    raise ValueError("预测文件须为 {records: [...]} 或 record 列表")


def resolve_rubric_path(rubric: Path | None, experiment_name: str | None) -> Path:
    if rubric is not None:
        return rubric.resolve()
    if experiment_name and experiment_name in _DIAGRAM_TO_RUBRIC:
        return _DIAGRAM_TO_RUBRIC[experiment_name]
    raise ValueError(
        "请指定 --rubric，或确保实验 JSON 顶层 name 为 class / usecase / sequence"
    )


def recalc(
    records: list[dict],
    true_list: list[dict],
    rubric_leaf_keys: set[str],
) -> tuple[dict[str, float | None], list[dict], list[str], int]:
    true_by_name = {item["name"]: item for item in true_list}
    updated: list[dict] = []
    missing: list[str] = []

    for rec in records:
        row = copy.deepcopy(rec)
        name = row.get("name")
        if not name or name not in true_by_name:
            missing.append(str(name))
            row["MAE"] = None
            row["MSE"] = None
            row["Kappa"] = None
            updated.append(row)
            continue
        sr.attach_item_metrics(row, true_by_name, rubric_leaf_keys)
        updated.append(row)

    y_true, y_pred = sr.collect_leaf_pairs(updated, true_list, rubric_leaf_keys)
    summary = sr.compute_mae_mse_kappa(y_true, y_pred)
    return summary, updated, missing, len(y_true)


def main() -> None:
    parser = argparse.ArgumentParser(description="重算实验 JSON 的 MAE / MSE / Kappa（与 score_runner 一致）")
    parser.add_argument(
        "--pred",
        type=Path,
        required=True,
        help="评完后的实验快照，如 baseline5/output/baseline5_class_xxx.json",
    )
    parser.add_argument(
        "--true",
        type=Path,
        required=True,
        help="真集 JSON，如 basemodel/true_set/total-class-low.json",
    )
    parser.add_argument(
        "--rubric",
        type=Path,
        default=None,
        help="评分 rubric（temp_metric/*.json）；默认由实验 JSON 的 name 字段推断",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default="./cc.json",
        help="可选：写入带更新指标的快照路径（不覆盖 --pred 除非路径相同）",
    )
    args = parser.parse_args()

    pred_raw = load_json(args.pred.resolve())
    true_list = load_json(args.true.resolve())
    if not isinstance(true_list, list):
        raise ValueError("真集须为 JSON 数组")

    records, envelope = extract_records(pred_raw)
    exp_name = envelope.get("name") if isinstance(envelope, dict) else None
    rubric_path = resolve_rubric_path(args.rubric, exp_name if isinstance(exp_name, str) else None)
    rubric = load_json(rubric_path)
    rubric_leaf_keys = set(sr.iter_leaf_metric_keys(rubric))

    summary, updated_records, missing, n_pairs = recalc(records, true_list, rubric_leaf_keys)

    print(f"预测文件: {args.pred}")
    print(f"真集:     {args.true}")
    print(f"Rubric:   {rubric_path}")
    print(f"样本数:   {len(records)}  对齐叶子对数: {n_pairs}")
    if missing:
        print(f"未在真集中匹配的 name ({len(missing)}): {', '.join(missing[:20])}")
        if len(missing) > 20:
            print("  ...")
    print(
        f"MAE={summary['MAE']:.6f}  MSE={summary['MSE']:.6f}  Kappa={summary['Kappa']:.6f}"
        if summary["MAE"] is not None
        else "MAE/MSE/Kappa: N/A"
    )

    print("\n--- 逐人 ---")
    for row in updated_records:
        mae, mse, kap = row.get("MAE"), row.get("MSE"), row.get("Kappa")
        if mae is None:
            print(f"  {row.get('name')}: 未匹配")
            continue
        print(f"  {row.get('name')}: MAE={mae:.4f}  MSE={mse:.4f}  Kappa={kap:.4f}")

    if args.out:
        out_path = args.out.resolve()
        if envelope is not None:
            payload = copy.deepcopy(envelope)
            payload["records"] = updated_records
            payload["MAE"] = summary["MAE"]
            payload["MSE"] = summary["MSE"]
            payload["Kappa"] = summary["Kappa"]
            payload["metrics_recalculated_from"] = {
                "true": str(args.true.resolve()),
                "rubric": str(rubric_path),
                "pred_source": str(args.pred.resolve()),
            }
        else:
            payload = updated_records
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n已写入: {out_path}")


if __name__ == "__main__":
    main()