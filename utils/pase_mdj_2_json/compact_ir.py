"""将完整 UML IR 压缩为供大模型评判用的精简 JSON（短 id、仅保留图语义）。"""

from __future__ import annotations

from typing import Any

from ir import UmlContainer, UmlDiagram

# 交给 LLM 评分的图类型
LLM_DIAGRAM_TYPES = frozenset({"use_case", "class", "sequence"})


def _operand_guard(
    containers: list[UmlContainer], fragment_id: str | None, operand_index: int | None
) -> str:
    if not fragment_id or not operand_index:
        return ""
    for c in containers:
        if c.id != fragment_id:
            continue
        for op in c.raw.get("operands") or []:
            if op.get("index") == operand_index:
                return (op.get("guard") or "") or ""
    return ""


def _short_id_for(
    diagram_type: str,
    *,
    element_type: str | None = None,
    container_type: str | None = None,
    counters: dict[str, int],
) -> str:
    """用例/类图元素用 C*；时序图生命线 L*、组合片段 F*。"""
    if diagram_type == "sequence":
        if element_type == "lifeline":
            counters["l"] += 1
            return f"L{counters['l']}"
        if container_type == "frame" or element_type == "frame":
            counters["f"] += 1
            return f"F{counters['f']}"
    counters["c"] += 1
    return f"C{counters['c']}"


def compact_diagram(d: UmlDiagram) -> dict[str, Any]:
    """单张图 → {diagram_type, diagram_name, elements, relations}。"""
    id_map: dict[str, str] = {}
    name_by_id: dict[str, str] = {}
    elements_out: list[dict[str, Any]] = []
    counters = {"c": 0, "l": 0, "f": 0}

    def _alloc(
        orig_id: str,
        name: str = "",
        *,
        element_type: str | None = None,
        container_type: str | None = None,
    ) -> str:
        if orig_id in id_map:
            return id_map[orig_id]
        short = _short_id_for(
            d.diagram_type,
            element_type=element_type,
            container_type=container_type,
            counters=counters,
        )
        id_map[orig_id] = short
        if name:
            name_by_id[orig_id] = name
        return short

    # 容器（系统边界 / 组合片段等）作为元素，便于用例归属表达
    for cont in d.containers:
        short = _alloc(cont.id, cont.name, container_type=cont.type)
        el_cont: dict[str, Any] = {
            "id": short,
            "type": cont.type,
            "name": cont.name or "",
        }
        op = cont.raw.get("interactionOperator")
        if isinstance(op, str) and op.strip():
            el_cont["operator"] = op.strip()
        if cont.type == "frame":
            raw_ops = cont.raw.get("operands") or []
            if raw_ops:
                el_cont["operands"] = [
                    {"index": o["index"], "guard": o.get("guard") or ""}
                    for o in raw_ops
                    if isinstance(o, dict) and "index" in o
                ]
        elements_out.append(el_cont)

    boundary_model_ids = {
        c.id for c in d.containers if c.type == "system_boundary"
    }
    for e in d.elements:
        short = _alloc(e.id, e.name, element_type=e.type)
        el: dict[str, Any] = {"id": short, "type": e.type, "name": e.name or ""}
        if e.attributes:
            el["attributes"] = list(e.attributes)
        if e.operations:
            el["operations"] = list(e.operations)
        # 用例 ↔ 系统边界：只在边界元素的 members 表达，不用 in / B* 关系
        if e.container:
            mapped = id_map.get(e.container)
            if mapped and not (
                d.diagram_type == "use_case"
                and e.type == "use_case"
                and e.container in boundary_model_ids
            ):
                el["in"] = mapped
        if e.order_index is not None:
            el["order_index"] = e.order_index
        elements_out.append(el)

    # 补齐仅出现在关系端点、未列入 elements 的 id（罕见）
    for rel in d.relations:
        for end in (rel.source, rel.target):
            if end and end not in id_map:
                node = d.get_element(end)
                _alloc(
                    end,
                    node.name if node else "",
                    element_type=node.type if node else None,
                )

    relations_out: list[dict[str, Any]] = []
    frame_members: dict[str, list[str]] = {}
    for i, rel in enumerate(d.relations, start=1):
        src = id_map.get(rel.source)
        tgt = id_map.get(rel.target)
        if not src or not tgt:
            continue
        rid = f"R{i}"
        item: dict[str, Any] = {
            "id": rid,
            "type": rel.type,
            "source": src,
            "target": tgt,
            "source_name": name_by_id.get(rel.source, ""),
            "target_name": name_by_id.get(rel.target, ""),
        }
        if rel.label:
            item["label"] = rel.label
        if rel.multiplicity_source:
            item["multiplicity_source"] = rel.multiplicity_source
        if rel.multiplicity_target:
            item["multiplicity_target"] = rel.multiplicity_target
        if rel.role_source:
            item["role_source"] = rel.role_source
        if rel.role_target:
            item["role_target"] = rel.role_target
        if rel.sequence_number is not None:
            item["sequence"] = rel.sequence_number
        if rel.fragment:
            fin = id_map.get(rel.fragment)
            if fin:
                item["in"] = fin
                frame_members.setdefault(fin, []).append(rid)
        if rel.operand_index is not None:
            item["operand"] = rel.operand_index
            guard = _operand_guard(d.containers, rel.fragment, rel.operand_index)
            if guard:
                item["guard"] = guard
        relations_out.append(item)

    for el in elements_out:
        if el.get("type") == "frame":
            mids = frame_members.get(el["id"], [])
            if mids:
                el["members"] = mids

    if d.diagram_type == "use_case":
        boundary_member_ids: dict[str, list[str]] = {}
        for e in d.elements:
            if e.type != "use_case" or not e.container:
                continue
            if e.container not in boundary_model_ids:
                continue
            uc_short = id_map.get(e.id)
            bd_short = id_map.get(e.container)
            if uc_short and bd_short:
                boundary_member_ids.setdefault(bd_short, []).append(uc_short)
        for el in elements_out:
            if el.get("type") == "system_boundary":
                mids = boundary_member_ids.get(el["id"], [])
                if mids:
                    el["members"] = mids

    return {
        "diagram_type": d.diagram_type,
        "diagram_name": d.diagram_name or "",
        "elements": elements_out,
        "relations": relations_out,
    }


def compact_diagrams(diagrams: list[UmlDiagram]) -> list[dict[str, Any]]:
    """过滤图类型并批量压缩。"""
    out: list[dict[str, Any]] = []
    for d in diagrams:
        if d.diagram_type not in LLM_DIAGRAM_TYPES:
            continue
        out.append(compact_diagram(d))
    return out