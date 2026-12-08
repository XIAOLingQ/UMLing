"""DeepSeek 按一级指标分批评分，并与真集对比计算 MAE / MSE / Kappa（仅 temp_metric 中的叶子指标）。"""

from __future__ import annotations

import copy
import json
import re
import sys
from dataclasses import dataclass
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
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if conversation:
        messages.extend(conversation)
    messages.append({"role": "user", "content": user_content})
    content = ""
    parsed: dict[str, Any] = {}
    last_err: Exception | None = None
    for attempt in range(3):
        resp = start_one_session(messages)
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
    return parsed, messages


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


def sum_metric_scores(metric_tree: dict[str, Any], max_per_leaf: int = 10) -> tuple[int, int]:
    score_sum = 0
    total_sum = 0

    def walk(node: dict[str, Any]) -> None:
        nonlocal score_sum, total_sum
        for k, v in node.items():
            if isinstance(v, dict) and _LEAF_KEY.match(k):
                s = v.get("score")
                if s is not None:
                    score_sum += int(s)
                    total_sum += max_per_leaf
            elif isinstance(v, dict):
                walk(v)

    walk(metric_tree)
    return score_sum, total_sum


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
        for leaf in rubric_leaf_keys:
            if leaf not in true_leaves or leaf not in pred_leaves:
                continue
            ts = true_leaves[leaf].get("score")
            ps = pred_leaves[leaf].get("score")
            if ts is None or ps is None:
                continue
            y_true.append(float(ts))
            y_pred.append(float(ps))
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
    for level_key in iter_first_level_keys(template["metric"]):
        level_rubric = rubric_for_level(full_rubric, level_key)
        user_prompt = build_user_prompt(
            requirement=cfg.requirement,
            diagram_type=cfg.diagram_type,
            level_key=level_key,
            level_rubric=level_rubric,
            uml_json=uml_json,
        )
        level_payload, conversation = call_level_scores(
            system_prompt=cfg.system_prompt,
            user_content=user_prompt,
            conversation=conversation,
        )
        apply_level_result(
            result["metric"],
            level_key,
            level_payload,
            template["metric"][level_key],
        )

    s, t = sum_metric_scores(result["metric"])
    result["score"] = str(s)
    result["total"] = str(t)
    return result


def _fmt_metric(v: float | None) -> str:
    return f"{v:.4f}" if v is not None else "N/A"


def run_job(cfg: ScoreJobConfig, *, max_items: int | None = None) -> dict[str, float | None]:
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    full_rubric = load_json(cfg.metric_path)
    template = load_output_template(cfg, full_rubric)
    true_list = load_json(cfg.calculate_path)
    rubric_leaves = set(iter_leaf_metric_keys(full_rubric))

    existing: list[dict[str, Any]] = []
    if cfg.output_path.is_file():
        existing = load_json(cfg.output_path)
        if not isinstance(existing, list):
            existing = []

    done_names = {x["name"] for x in existing if x.get("name")}
    results = list(existing)

    items = load_json(cfg.input_uml_path)
    if max_items is not None:
        items = items[:max_items]

    for item in items:
        if item["name"] in done_names:
            continue
        print(f"[{cfg.name}] 评分: {item['name']} …", flush=True)
        scored = score_one_item(item, cfg, full_rubric, template)
        results.append(scored)
        cfg.output_path.write_text(
            json.dumps(results, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        done_names.add(item["name"])

    y_true, y_pred = collect_leaf_pairs(results, true_list, rubric_leaves)
    metrics = compute_mae_mse_kappa(y_true, y_pred)
    print(
        f"[{cfg.name}] 对齐叶子分数 n={len(y_true)}  "
        f"MAE={_fmt_metric(metrics['MAE'])}  "
        f"MSE={_fmt_metric(metrics['MSE'])}  "
        f"Kappa={_fmt_metric(metrics['Kappa'])}",
        flush=True,
    )
    print(f"[{cfg.name}] 已写入 {cfg.output_path}", flush=True)
    return metrics