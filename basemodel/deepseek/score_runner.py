"""DeepSeek 按一级指标分批评分，并与真集对比计算 MAE / MSE / Kappa（temp_metric 全部叶子；null 按满分对齐）。"""

from __future__ import annotations

import copy
import json
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from util import start_one_session

_PARSE_DIR = Path(__file__).resolve().parents[2] / "utils" / "pase_mdj_2_json"
if str(_PARSE_DIR) not in sys.path:
    sys.path.insert(0, str(_PARSE_DIR))

from util_parsemdj_main import parse_mdj  # noqa: E402

_BASE = Path(r"E:\UMLing\basemodel")
_TRUE_SET_DIR = _BASE / "true_set"
_UML_SET_DIR = _BASE / "uml_set"
_OUTPUT_DIR = Path(__file__).resolve().parent / "output"

_LEAF_KEY = re.compile(r"^(?:CC|UC|SC)\d+\.\d+$")
_LEVEL_KEY = re.compile(r"^(?:CC|UC|SC)\d+$")
_FULL_MARK_SCORE = 10.0


@dataclass
class ScoreJobConfig:
    name: str
    diagram_type: str  # parse_mdj: use_case | class | sequence
    metric_path: Path
    output_format_path: Path
    input_uml_path: Path
    calculate_path: Path
    output_path: Path
    system_prompt: str
    requirement: str = ""
    # 指定既有实验快照（含 records）时，从中续跑并继续写入同一文件
    resume_snapshot_path: Path | None = None


def resolve_mdj_path(rel: str) -> Path:
    rel = rel.replace("\\", "/").lstrip("./")
    if rel.startswith("uml/"):
        return (_UML_SET_DIR / rel[4:]).resolve()
    return (_TRUE_SET_DIR / rel).resolve()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def iter_first_level_keys(metric_tree: dict[str, Any]) -> list[str]:
    return [k for k in metric_tree if _LEVEL_KEY.match(k)]


def iter_leaf_metric_keys(metric_tree: dict[str, Any]) -> list[str]:
    keys: list[str] = []

    def walk(node: dict[str, Any]) -> None:
        for k, v in node.items():
            if isinstance(v, dict) and _LEAF_KEY.match(k):
                keys.append(k)
            elif isinstance(v, dict):
                walk(v)

    walk(metric_tree)
    return keys


def build_metric_template_from_rubric(rubric: dict[str, Any]) -> dict[str, Any]:
    metric: dict[str, Any] = {}
    for level_key in iter_first_level_keys(rubric):
        level = rubric[level_key]
        if not isinstance(level, dict):
            continue
        bucket: dict[str, Any] = {}
        for k in level:
            if _LEAF_KEY.match(k):
                bucket[k] = {"score": None, "comment": None}
        metric[level_key] = bucket
    return metric


def load_output_template(cfg: ScoreJobConfig, rubric: dict[str, Any]) -> dict[str, Any]:
    if cfg.output_format_path.is_file():
        raw = load_json(cfg.output_format_path)
        if isinstance(raw, list):
            raw = raw[0] if raw else {}
        template = {
            "name": raw.get("name"),
            "score": raw.get("score"),
            "total": raw.get("total"),
            "metric": copy.deepcopy(raw.get("metric") or {}),
        }
    else:
        template = {
            "name": None,
            "score": None,
            "total": None,
            "metric": build_metric_template_from_rubric(rubric),
        }

    rubric_metric = build_metric_template_from_rubric(rubric)
    # 仅保留评分模板（temp_metric）中的一级与叶子指标
    template["metric"] = rubric_metric
    return template


def rubric_for_level(full_rubric: dict[str, Any], level_key: str) -> dict[str, Any]:
    block = full_rubric.get(level_key)
    if block is None or not isinstance(block, dict):
        raise KeyError(f"评分标准中缺少一级指标: {level_key}")
    out: dict[str, Any] = {"name": block.get("name", level_key)}
    for k, v in block.items():
        if _LEAF_KEY.match(k):
            out[k] = v
    return out


def build_user_prompt(
    *,
    requirement: str,
    diagram_type: str,
    level_key: str,
    level_rubric: dict[str, Any],
    uml_json: dict[str, Any],
) -> str:
    sub_keys = [k for k in level_rubric if _LEAF_KEY.match(k)]
    example = {k: {"score": 0, "comment": "简要理由"} for k in sub_keys}
    req_block = requirement.strip() or "（未提供题目正文，请结合图中语义与评分标准打分。）"
    return f"""请根据「题目需求」与「本一级指标下的评分标准」，对学生提交的 UML 图（JSON）打分。

## 题目需求
{req_block}

## 图类型
{diagram_type}

## 当前仅评价的一级指标
{level_key}: {level_rubric.get("name", "")}

## 本一级指标下的评分标准（JSON）
{json.dumps(level_rubric, ensure_ascii=False, indent=2)}

## 学生 UML 图（JSON）
{json.dumps(uml_json, ensure_ascii=False, indent=2)}

## 输出要求
1. 只输出一个 JSON 对象，不要 Markdown 代码块或其它文字。
2. 键名必须且仅能包含：{", ".join(sub_keys)}。
3. 每个键的值为 {{"score": 整数0-10或null, "comment": 字符串或null}}。
4. 若标准为可选项且图中无可评内容，score 填 null。
5. 示例结构：{json.dumps(example, ensure_ascii=False)}
"""


def _empty_token_usage() -> dict[str, int]:
    return {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "api_calls": 0,
    }


def _usage_from_response(resp: Any) -> dict[str, int]:
    usage = _empty_token_usage()
    usage["api_calls"] = 1
    raw = getattr(resp, "usage", None)
    if raw is None:
        return usage
    usage["prompt_tokens"] = int(getattr(raw, "prompt_tokens", 0) or 0)
    usage["completion_tokens"] = int(getattr(raw, "completion_tokens", 0) or 0)
    usage["total_tokens"] = int(getattr(raw, "total_tokens", 0) or 0)
    if usage["total_tokens"] == 0:
        usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]
    return usage


def _merge_token_usage(acc: dict[str, int], delta: dict[str, int]) -> None:
    for key in ("prompt_tokens", "completion_tokens", "total_tokens", "api_calls"):
        acc[key] = acc.get(key, 0) + int(delta.get(key, 0) or 0)


def _sum_records_token_usage(records: list[dict[str, Any]]) -> dict[str, int]:
    total = _empty_token_usage()
    for rec in records:
        tu = rec.get("token_usage")
        if isinstance(tu, dict):
            _merge_token_usage(total, tu)
    return total


def _fmt_token_usage(usage: dict[str, int]) -> str:
    return (
        f"prompt={usage.get('prompt_tokens', 0)}  "
        f"completion={usage.get('completion_tokens', 0)}  "
        f"total={usage.get('total_tokens', 0)}  "
        f"calls={usage.get('api_calls', 0)}"
    )


def _summarize_inference_timing(
    records: list[dict[str, Any]],
    *,
    run_wall_seconds: float | None = None,
) -> dict[str, float | int | None]:
    secs: list[float] = []
    for rec in records:
        raw = rec.get("inference_seconds")
        if isinstance(raw, (int, float)) and raw >= 0:
            secs.append(float(raw))
    total = sum(secs)
    n = len(secs)
    out: dict[str, float | int | None] = {
        "total_inference_seconds": round(total, 3),
        "average_inference_seconds_per_sample": round(total / n, 3) if n else None,
        "scored_sample_count": n,
    }
    if run_wall_seconds is not None:
        out["run_wall_seconds"] = round(run_wall_seconds, 3)
    return out


def _fmt_timing(timing: dict[str, float | int | None]) -> str:
    avg = timing.get("average_inference_seconds_per_sample")
    avg_s = f"{avg:.3f}s" if isinstance(avg, (int, float)) else "N/A"
    total = timing.get("total_inference_seconds")
    total_s = f"{total:.3f}s" if isinstance(total, (int, float)) else "N/A"
    wall = timing.get("run_wall_seconds")
    wall_s = f"{wall:.3f}s" if isinstance(wall, (int, float)) else "N/A"
    return f"avg/sample={avg_s}  total_infer={total_s}  run_wall={wall_s}"


def extract_json_object(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", text)
        if not m:
            raise
        return json.loads(m.group())


def call_level_scores(
    *,
    system_prompt: str,
    user_content: str,
    conversation: list[dict[str, str]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, str]], dict[str, int]]:
    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if conversation:
        messages.extend(conversation)
    messages.append({"role": "user", "content": user_content})
    content = ""
    parsed: dict[str, Any] = {}
    usage = _empty_token_usage()
    last_err: Exception | None = None
    for attempt in range(3):
        # print(messages)
        resp = start_one_session(messages)
        _merge_token_usage(usage, _usage_from_response(resp))
        content = resp.choices[0].message.content or ""
        try:
            parsed = extract_json_object(content)
            last_err = None
            break
        except (json.JSONDecodeError, ValueError) as e:
            last_err = e
            messages.append(
                {
                    "role": "user",
                    "content": "上次输出无法解析为 JSON，请严格只输出一个 JSON 对象，不要其它文字。",
                }
            )
    if last_err is not None:
        raise RuntimeError(f"模型未返回合法 JSON: {content[:500]!r}") from last_err
    messages.append({"role": "assistant", "content": content})
    return parsed, messages, usage


def apply_level_result(
    result_metric: dict[str, Any],
    level_key: str,
    level_payload: dict[str, Any],
    template_level: dict[str, Any],
) -> None:
    bucket = result_metric.setdefault(level_key, copy.deepcopy(template_level))
    for sub_key, tpl in template_level.items():
        if not _LEAF_KEY.match(sub_key):
            continue
        if sub_key in level_payload and isinstance(level_payload[sub_key], dict):
            got = level_payload[sub_key]
            bucket[sub_key] = {
                "score": got.get("score"),
                "comment": got.get("comment"),
            }
        else:
            bucket[sub_key] = copy.deepcopy(tpl)


def sum_metric_scores(metric_tree: dict[str, Any], max_per_leaf: int = 10) -> tuple[float, int]:
    score_sum = 0.0
    total_sum = 0

    def walk(node: dict[str, Any]) -> None:
        nonlocal score_sum, total_sum
        for k, v in node.items():
            if isinstance(v, dict) and _LEAF_KEY.match(k):
                s = v.get("score")
                if s is not None:
                    score_sum += float(s)
                    total_sum += max_per_leaf
            elif isinstance(v, dict):
                walk(v)

    walk(metric_tree)
    return round(score_sum, 2), total_sum


def _flatten_leaves(metric_tree: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}

    def walk(node: dict[str, Any]) -> None:
        for k, v in node.items():
            if isinstance(v, dict) and _LEAF_KEY.match(k):
                out[k] = v
            elif isinstance(v, dict):
                walk(v)

    walk(metric_tree)
    return out


def _raw_leaf_score(leaves: dict[str, dict[str, Any]], leaf: str) -> Any:
    node = leaves.get(leaf)
    if not isinstance(node, dict):
        return None
    return node.get("score")


def _score_for_metric(raw: Any, *, full_mark: float = _FULL_MARK_SCORE) -> float:
    """评分指标对齐：缺失或 null 视为满分（人工未评 / 不适用）。"""
    if raw is None:
        return full_mark
    return float(raw)


def collect_leaf_pairs_for_item(
    pred: dict[str, Any],
    true_item: dict[str, Any],
    rubric_leaf_keys: set[str],
) -> tuple[list[float], list[float]]:
    y_pred: list[float] = []
    y_true: list[float] = []
    true_leaves = _flatten_leaves(true_item["metric"])
    pred_leaves = _flatten_leaves(pred["metric"])
    for leaf in sorted(rubric_leaf_keys):
        y_true.append(_score_for_metric(_raw_leaf_score(true_leaves, leaf)))
        y_pred.append(_score_for_metric(_raw_leaf_score(pred_leaves, leaf)))
    return y_true, y_pred


def attach_item_metrics(
    pred: dict[str, Any],
    true_by_name: dict[str, dict[str, Any]],
    rubric_leaf_keys: set[str],
) -> None:
    name = pred.get("name")
    if not name or name not in true_by_name:
        pred["MAE"] = None
        pred["MSE"] = None
        pred["Kappa"] = None
        return
    y_true, y_pred = collect_leaf_pairs_for_item(pred, true_by_name[name], rubric_leaf_keys)
    metrics = compute_mae_mse_kappa(y_true, y_pred)
    pred["MAE"] = metrics["MAE"]
    pred["MSE"] = metrics["MSE"]
    pred["Kappa"] = metrics["Kappa"]


def collect_leaf_pairs(
    pred_list: list[dict[str, Any]],
    true_list: list[dict[str, Any]],
    rubric_leaf_keys: set[str],
) -> tuple[list[float], list[float]]:
    true_by_name = {item["name"]: item for item in true_list}
    y_pred: list[float] = []
    y_true: list[float] = []
    for pred in pred_list:
        name = pred.get("name")
        if not name or name not in true_by_name:
            continue
        true_leaves = _flatten_leaves(true_by_name[name]["metric"])
        pred_leaves = _flatten_leaves(pred["metric"])
        for leaf in sorted(rubric_leaf_keys):
            y_true.append(_score_for_metric(_raw_leaf_score(true_leaves, leaf)))
            y_pred.append(_score_for_metric(_raw_leaf_score(pred_leaves, leaf)))
    return y_true, y_pred


def compute_mae_mse_kappa(y_true: list[float], y_pred: list[float]) -> dict[str, float | None]:
    if not y_true:
        return {"MAE": None, "MSE": None, "Kappa": None}
    n = len(y_true)
    mae = sum(abs(a - b) for a, b in zip(y_true, y_pred)) / n
    mse = sum((a - b) ** 2 for a, b in zip(y_true, y_pred)) / n
    kappa_val: float | None
    try:
        from sklearn.metrics import cohen_kappa_score

        y_t = [int(round(x)) for x in y_true]
        y_p = [int(round(x)) for x in y_pred]
        kappa_val = float(cohen_kappa_score(y_t, y_p))
    except Exception:
        agree = sum(1 for a, b in zip(y_true, y_pred) if int(round(a)) == int(round(b)))
        kappa_val = agree / n if n else None
    return {"MAE": mae, "MSE": mse, "Kappa": kappa_val}


def score_one_item(
    item: dict[str, Any],
    cfg: ScoreJobConfig,
    full_rubric: dict[str, Any],
    template: dict[str, Any],
) -> dict[str, Any]:
    mdj_path = resolve_mdj_path(item["path"])
    diagrams = parse_mdj(mdj_path, cfg.diagram_type)
    if not diagrams:
        raise FileNotFoundError(f"{mdj_path} 中无 {cfg.diagram_type!r} 图")
    uml_json = diagrams[0]

    result = copy.deepcopy(template)
    result["name"] = item["name"]
    result["path"] = item["path"]

    conversation: list[dict[str, str]] | None = None
    token_usage = _empty_token_usage()
    for level_key in iter_first_level_keys(template["metric"]):
        level_rubric = rubric_for_level(full_rubric, level_key)
        user_prompt = build_user_prompt(
            requirement=cfg.requirement,
            diagram_type=cfg.diagram_type,
            level_key=level_key,
            level_rubric=level_rubric,
            uml_json=uml_json,
        )
        level_payload, conversation, call_usage = call_level_scores(
            system_prompt=cfg.system_prompt,
            user_content=user_prompt,
            conversation=conversation,
        )
        _merge_token_usage(token_usage, call_usage)
        apply_level_result(
            result["metric"],
            level_key,
            level_payload,
            template["metric"][level_key],
        )

    s, t = sum_metric_scores(result["metric"])
    result["score"] = str(s)
    result["total"] = str(t)
    result["token_usage"] = token_usage
    return result


def _fmt_metric(v: float | None) -> str:
    return f"{v:.4f}" if v is not None else "N/A"


def load_resume_snapshot(
    path: Path,
    *,
    expected_name: str,
) -> tuple[list[dict[str, Any]], str]:
    if not path.is_file():
        raise FileNotFoundError(f"续跑快照不存在: {path}")
    raw = load_json(path)
    if isinstance(raw, dict) and isinstance(raw.get("records"), list):
        snap_name = raw.get("name")
        if snap_name and snap_name != expected_name:
            raise ValueError(
                f"快照图类型为 {snap_name!r}，与当前任务 {expected_name!r} 不一致: {path}"
            )
        experiment_time = raw.get("experiment_time")
        if not isinstance(experiment_time, str) or not experiment_time.strip():
            experiment_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return list(raw["records"]), experiment_time
    if isinstance(raw, list):
        return list(raw), datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    raise ValueError(f"无法从快照解析 records: {path}")


def _write_experiment_json(
    *,
    snapshot_path: Path,
    cfg: ScoreJobConfig,
    experiment_time: str,
    results: list[dict[str, Any]],
    summary: dict[str, float | None],
    run_wall_seconds: float | None = None,
) -> None:
    payload = {
        "name": cfg.name,
        "experiment_time": experiment_time,
        "MAE": summary["MAE"],
        "MSE": summary["MSE"],
        "Kappa": summary["Kappa"],
        "token_usage": _sum_records_token_usage(results),
        "timing": _summarize_inference_timing(results, run_wall_seconds=run_wall_seconds),
        "records": results,
    }
    snapshot_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def run_job(cfg: ScoreJobConfig, *, max_items: int | None = None) -> dict[str, float | None]:
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if cfg.resume_snapshot_path is not None:
        snapshot_path = cfg.resume_snapshot_path.resolve()
        results, experiment_time = load_resume_snapshot(
            snapshot_path,
            expected_name=cfg.name,
        )
        done_names = {x["name"] for x in results if x.get("name")}
        print(
            f"[{cfg.name}] 从快照续跑: {snapshot_path}  "
            f"已完成 {len(done_names)} 条  experiment_time={experiment_time}",
            flush=True,
        )
    else:
        started = datetime.now()
        experiment_time = started.strftime("%Y-%m-%d %H:%M:%S")
        snapshot_path = _OUTPUT_DIR / f"{cfg.name}_{started.strftime('%Y%m%d_%H%M%S')}.json"

        existing: list[dict[str, Any]] = []
        if cfg.output_path.is_file():
            existing = load_json(cfg.output_path)
            if not isinstance(existing, list):
                existing = []

        done_names = {x["name"] for x in existing if x.get("name")}
        results = list(existing)
        if done_names:
            print(
                f"[{cfg.name}] 从 output_path 续跑: {cfg.output_path.resolve()}  "
                f"已完成 {len(done_names)} 条（未指定 resume_snapshot_path 时也会读此文件）",
                flush=True,
            )

    full_rubric = load_json(cfg.metric_path)
    template = load_output_template(cfg, full_rubric)
    true_list = load_json(cfg.calculate_path)
    true_by_name = {item["name"]: item for item in true_list}
    rubric_leaves = set(iter_leaf_metric_keys(full_rubric))

    items = load_json(cfg.input_uml_path)
    if max_items is not None:
        items = items[:max_items]

    job_start = time.perf_counter()

    def persist_results() -> dict[str, float | None]:
        for rec in results:
            attach_item_metrics(rec, true_by_name, rubric_leaves)
        y_true, y_pred = collect_leaf_pairs(results, true_list, rubric_leaves)
        summary = compute_mae_mse_kappa(y_true, y_pred)
        cfg.output_path.write_text(
            json.dumps(results, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        _write_experiment_json(
            snapshot_path=snapshot_path,
            cfg=cfg,
            experiment_time=experiment_time,
            results=results,
            summary=summary,
            run_wall_seconds=time.perf_counter() - job_start,
        )
        return summary

    for item in items:
        if item["name"] in done_names:
            continue
        print(f"[{cfg.name}] 评分: {item['name']} …", flush=True)
        infer_start = time.perf_counter()
        scored = score_one_item(item, cfg, full_rubric, template)
        scored["inference_seconds"] = round(time.perf_counter() - infer_start, 3)
        attach_item_metrics(scored, true_by_name, rubric_leaves)
        results.append(scored)
        persist_results()
        done_names.add(item["name"])
        y_item_t, _ = collect_leaf_pairs_for_item(scored, true_by_name[item["name"]], rubric_leaves)
        item_tokens = scored.get("token_usage") if isinstance(scored.get("token_usage"), dict) else {}
        print(
            f"  {item['name']}  n叶子={len(y_item_t)}  "
            f"MAE={_fmt_metric(scored.get('MAE'))}  "
            f"MSE={_fmt_metric(scored.get('MSE'))}  "
            f"Kappa={_fmt_metric(scored.get('Kappa'))}  "
            f"tokens({_fmt_token_usage(item_tokens)})  "
            f"time={scored.get('inference_seconds')}s",
            flush=True,
        )

    metrics = persist_results()
    n_pairs = len(collect_leaf_pairs(results, true_list, rubric_leaves)[0])
    total_tokens = _sum_records_token_usage(results)
    timing = _summarize_inference_timing(results, run_wall_seconds=time.perf_counter() - job_start)
    print(
        f"[{cfg.name}] 对齐叶子分数 n={n_pairs}  "
        f"MAE={_fmt_metric(metrics['MAE'])}  "
        f"MSE={_fmt_metric(metrics['MSE'])}  "
        f"Kappa={_fmt_metric(metrics['Kappa'])}",
        flush=True,
    )
    print(f"[{cfg.name}] 累计 token: {_fmt_token_usage(total_tokens)}", flush=True)
    print(f"[{cfg.name}] 推理耗时: {_fmt_timing(timing)}", flush=True)
    print(f"[{cfg.name}] 已写入 {cfg.output_path}", flush=True)
    print(f"[{cfg.name}] 实验结果 {snapshot_path}", flush=True)
    return metrics