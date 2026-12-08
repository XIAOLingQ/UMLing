"""从 Excel 人工打分表 + temp_metric 模板，重新登记 total-*.json（按指标名称/描述对齐编号）。"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import pandas as pd

_BASE = Path(__file__).resolve().parents[1]
_METRIC_DIR = _BASE / "temp_metric"
_TRUE_SET_DIR = Path(__file__).resolve().parent

_LEVEL_KEY = re.compile(r"^(?:CC|UC|SC)\d+$")
_LEAF_KEY = re.compile(r"^(?:CC|UC|SC)\d+\.\d+$")
_SEC_COL_LEAF = re.compile(r"^((?:CC|UC|SC)\d+\.\d+)\s*(.*)$")
_STUDENT_HEAD = re.compile(r"^([A-D])-(.+)$")

_DIAGRAM_SECTION = {
    "用例图": "usecase",
    "类图": "class",
    "时序图": "sequence",
}

_JOBS = (
    ("class.json", "total-class.json"),
    ("sequence.json", "total-sequence.json"),
    ("usecase.json", "total-usecase.json"),
)

_EXCEL_GLOB = "UML*.xlsx"


@dataclass
class ExcelMetricRow:
    diagram: str
    excel_code: str
    name: str
    description: str
    scores: dict[str, tuple[int | None, str | None]] = field(default_factory=dict)


@dataclass
class RubricLeaf:
    level_key: str
    leaf_key: str
    name: str
    description: str


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def norm_text(s: str | None) -> str:
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", str(s)).strip()
    s = re.sub(r"\s+", "", s)
    return s


def desc_prefix(s: str | None, n: int = 48) -> str:
    s = unicodedata.normalize("NFKC", str(s or "")).strip()
    return s[:n]


def parse_score_cell(v: Any) -> int | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, str):
        t = v.strip()
        if t in ("×", "x", "X", "-", "—", "N/A", "NA", ""):
            return None
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def parse_comment_cell(v: Any) -> str | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    s = str(v).strip()
    return s if s else None


def parse_excel_workbook(path: Path) -> list[ExcelMetricRow]:
    df = pd.read_excel(path, header=None)
    student_cols: list[tuple[int, str, str]] = []
    for c in range(df.shape[1]):
        h = df.iloc[0, c]
        if not isinstance(h, str):
            continue
        m = _STUDENT_HEAD.match(h.strip())
        if m:
            student_cols.append((c, m.group(1), m.group(2).strip()))

    rows: list[ExcelMetricRow] = []
    current_diagram: str | None = None

    for r_idx in range(len(df)):
        sec = df.iloc[r_idx, 0]
        if isinstance(sec, str) and sec.strip() in _DIAGRAM_SECTION:
            current_diagram = _DIAGRAM_SECTION[sec.strip()]
            continue
        if r_idx <= 1 or not current_diagram:
            continue

        sec_col = df.iloc[r_idx, 1]
        if not isinstance(sec_col, str) or not sec_col.strip():
            continue
        m = _SEC_COL_LEAF.match(sec_col.strip())
        if not m:
            continue

        excel_code, name = m.group(1), m.group(2).strip()
        desc = df.iloc[r_idx, 2]
        description = str(desc).strip() if isinstance(desc, str) else ""

        scores: dict[str, tuple[int | None, str | None]] = {}
        for col, _grp, stu_name in student_cols:
            sc = parse_score_cell(df.iloc[r_idx, col])
            cm = parse_comment_cell(df.iloc[r_idx, col + 1] if col + 1 < df.shape[1] else None)
            scores[stu_name] = (sc, cm)

        rows.append(
            ExcelMetricRow(
                diagram=current_diagram,
                excel_code=excel_code,
                name=name,
                description=description,
                scores=scores,
            )
        )
    return rows


def load_all_excel_rows() -> dict[str, list[ExcelMetricRow]]:
    merged: dict[str, dict[str, ExcelMetricRow]] = {
        "class": {},
        "sequence": {},
        "usecase": {},
    }
    for path in sorted(_TRUE_SET_DIR.glob(_EXCEL_GLOB)):
        for row in parse_excel_workbook(path):
            bucket = merged[row.diagram]
            if row.excel_code not in bucket:
                bucket[row.excel_code] = ExcelMetricRow(
                    diagram=row.diagram,
                    excel_code=row.excel_code,
                    name=row.name,
                    description=row.description,
                    scores=dict(row.scores),
                )
            else:
                bucket[row.excel_code].scores.update(row.scores)
    return {k: list(v.values()) for k, v in merged.items()}


def rubric_leaves(rubric: dict[str, Any]) -> list[RubricLeaf]:
    out: list[RubricLeaf] = []
    for level_key, level in rubric.items():
        if not _LEVEL_KEY.match(level_key) or not isinstance(level, dict):
            continue
        for leaf_key, meta in level.items():
            if not _LEAF_KEY.match(leaf_key) or not isinstance(meta, dict):
                continue
            out.append(
                RubricLeaf(
                    level_key=level_key,
                    leaf_key=leaf_key,
                    name=str(meta.get("name", "")),
                    description=str(meta.get("description", "")),
                )
            )
    return out


def _level_of_code(code: str) -> str:
    return code.rsplit(".", 1)[0]


def _rows_for_leaf(leaf: RubricLeaf, excel_rows: list[ExcelMetricRow]) -> list[ExcelMetricRow]:
    want = leaf.level_key
    scoped = [r for r in excel_rows if _level_of_code(r.excel_code) == want]
    return scoped if scoped else list(excel_rows)


def match_score(
    leaf: RubricLeaf, excel_rows: list[ExcelMetricRow]
) -> ExcelMetricRow | None:
    excel_rows = _rows_for_leaf(leaf, excel_rows)
    tn, td = norm_text(leaf.name), desc_prefix(leaf.description)
    for r in excel_rows:
        if r.excel_code == leaf.leaf_key and norm_text(r.name) == tn:
            return r
    exact_name = [r for r in excel_rows if norm_text(r.name) == tn]
    if len(exact_name) == 1:
        only = exact_name[0]
        if SequenceMatcher(None, desc_prefix(only.description), td).ratio() >= 0.55:
            return only
    if len(exact_name) > 1:
        best = max(
            exact_name,
            key=lambda r: SequenceMatcher(None, desc_prefix(r.description), td).ratio(),
        )
        if SequenceMatcher(None, desc_prefix(best.description), td).ratio() >= 0.55:
            return best

    # 名称略有差异（如「使用正确性」vs「方向正确性」）时，用关键字辅助
    keyword_rows = [
        r
        for r in excel_rows
        if (
            ("include" in norm_text(r.name).lower() or "extend" in norm_text(r.name).lower())
            and ("include" in norm_text(leaf.name).lower() or "extend" in norm_text(leaf.name).lower())
            and "方向" in r.name
            and ("方向" in leaf.description or "箭头" in leaf.description)
        )
    ]
    if len(keyword_rows) == 1:
        return keyword_rows[0]

    if leaf.leaf_key.endswith(".2") and "方向" in leaf.description:
        for r in excel_rows:
            if r.excel_code == leaf.leaf_key and "方向" in r.name:
                return r

    partial_name = [
        r
        for r in excel_rows
        if norm_text(leaf.name)[:4] and norm_text(leaf.name)[:4] in norm_text(r.name)
    ]
    if len(partial_name) == 1:
        return partial_name[0]

    by_desc = [
        r
        for r in excel_rows
        if desc_prefix(r.description) == td
        or desc_prefix(r.description).startswith(td[:24])
        or td.startswith(desc_prefix(r.description)[:24])
    ]
    if len(by_desc) == 1:
        return by_desc[0]

    scored: list[tuple[float, ExcelMetricRow]] = []
    for r in excel_rows:
        ratio = SequenceMatcher(None, desc_prefix(r.description), td).ratio()
        name_bonus = 0.15 if norm_text(r.name) == tn else 0.0
        scored.append((ratio + name_bonus, r))
    scored.sort(key=lambda x: x[0], reverse=True)
    if scored and scored[0][0] >= 0.72:
        if len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.08:
            return scored[0][1]
    return None


def build_metric_skeleton(rubric: dict[str, Any]) -> dict[str, Any]:
    metric: dict[str, Any] = {}
    for level_key, level in rubric.items():
        if not _LEVEL_KEY.match(level_key) or not isinstance(level, dict):
            continue
        bucket: dict[str, Any] = {}
        for sub_key in level:
            if _LEAF_KEY.match(sub_key):
                bucket[sub_key] = {"score": None, "comment": None}
        metric[level_key] = bucket
    return metric


def sum_scores(metric_tree: dict[str, Any], max_per_leaf: int = 10) -> tuple[int, int]:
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


def flatten_leaves(metric: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for lk, lv in metric.items():
        if not isinstance(lv, dict):
            continue
        for sk, sv in lv.items():
            if _LEAF_KEY.match(sk) and isinstance(sv, dict):
                out[sk] = sv
    return out


def fallback_from_old_json(
    leaf: RubricLeaf,
    old_metric: dict[str, Any],
    excel_rows: list[ExcelMetricRow],
) -> dict[str, Any] | None:
    """姓名仅在 JSON 时：用旧分通过 Excel 行描述反查到模板叶子。"""
    old_flat = flatten_leaves(old_metric)
    direct = old_flat.get(leaf.leaf_key)
    if direct is not None and direct.get("score") is not None:
        return {"score": direct.get("score"), "comment": direct.get("comment")}

    ex = match_score(leaf, excel_rows)
    if ex is None:
        return None
    for old_key, old_val in old_flat.items():
        if old_key == ex.excel_code:
            return {"score": old_val.get("score"), "comment": old_val.get("comment")}
    return None


def register_dataset(
    rubric_path: Path,
    dataset_path: Path,
    excel_rows: list[ExcelMetricRow],
) -> dict[str, Any]:
    rubric = load_json(rubric_path)
    data = load_json(dataset_path)
    leaves = rubric_leaves(rubric)
    skeleton = build_metric_skeleton(rubric)

    mapping_report: list[str] = []
    for leaf in leaves:
        ex = match_score(leaf, excel_rows)
        if ex:
            mapping_report.append(f"  {leaf.leaf_key} <- {ex.excel_code} ({leaf.name})")
        else:
            mapping_report.append(f"  !! 未匹配 Excel: {leaf.leaf_key} {leaf.name}")

    old_by_name = {item["name"]: item for item in data}
    new_data: list[dict[str, Any]] = []

    for item in data:
        name = item["name"]
        metric = build_metric_skeleton(rubric)
        old_metric = item.get("metric") or {}

        for leaf in leaves:
            cell = metric[leaf.level_key][leaf.leaf_key]
            ex = match_score(leaf, excel_rows)
            if ex and name in ex.scores:
                sc, cm = ex.scores[name]
                cell["score"] = sc
                cell["comment"] = cm
            else:
                fb = fallback_from_old_json(leaf, old_metric, excel_rows)
                if fb:
                    cell["score"] = fb.get("score")
                    cell["comment"] = fb.get("comment")

        s, t = sum_scores(metric)
        new_item = {
            "name": name,
            "score": str(s),
            "total": str(t),
            "metric": metric,
        }
        if "requirement" in item:
            new_item["requirement"] = item["requirement"]
        if "path" in item:
            new_item["path"] = item["path"]
        elif name in old_by_name and "path" in old_by_name[name]:
            new_item["path"] = old_by_name[name]["path"]
        new_data.append(new_item)

    dataset_path.write_text(json.dumps(new_data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "count": len(new_data),
        "mapping": mapping_report,
        "unmapped_rubric": [ln for ln in mapping_report if ln.startswith("  !!")],
    }


def main() -> None:
    excel_by_diagram = load_all_excel_rows()
    for metric_name, dataset_name in _JOBS:
        diagram = metric_name.replace(".json", "")
        stats = register_dataset(
            _METRIC_DIR / metric_name,
            _TRUE_SET_DIR / dataset_name,
            excel_by_diagram[diagram],
        )
        print(f"=== {dataset_name} ===")
        print(f"  登记 {stats['count']} 人")
        for line in stats["mapping"]:
            print(line)
        if stats["unmapped_rubric"]:
            print(f"  警告: {len(stats['unmapped_rubric'])} 个模板指标未对上 Excel")


if __name__ == "__main__":
    main()