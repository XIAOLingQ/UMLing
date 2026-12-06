"""将完整 UML IR 压缩为供大模型评判用的精简 JSON（短 id、仅保留图语义）。"""

from __future__ import annotations

from typing import Any

from ir import UmlDiagram

# 交给 LLM 评分的图类型
LLM_DIAGRAM_TYPES = frozenset({"use_case", "class", "sequence"})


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
        elements_out.append(el_cont)

    for e in d.elements:
        short = _alloc(e.id, e.name, element_type=e.type)
        el: dict[str, Any] = {"id": short, "type": e.type, "name": e.name or ""}
        if e.attributes:
            el["attributes"] = list(e.attributes)
        if e.operations:
            el["operations"] = list(e.operations)
        if e.container:
            mapped = id_map.get(e.container)
            if mapped:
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
    for i, rel in enumerate(d.relations, start=1):
        src = id_map.get(rel.source)
        tgt = id_map.get(rel.target)
        if not src or not tgt:
            continue
        item: dict[str, Any] = {
            "id": f"R{i}",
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
        relations_out.append(item)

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