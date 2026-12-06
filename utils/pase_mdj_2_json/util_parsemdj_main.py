from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from compact_ir import LLM_DIAGRAM_TYPES, compact_diagrams
from mdj import parse_mdj_file


def parse_mdj(
    path: str | Path,
    diagram_type: str | None = None,
) -> list[dict[str, Any]]:
    """读取 `.mdj`，返回精简后的图列表（用例 / 类 / 时序图）。

    若指定 ``diagram_type``，只保留该类型的图（可能为空列表）。
    """
    if diagram_type is not None and diagram_type not in LLM_DIAGRAM_TYPES:
        raise ValueError(
            f"diagram_type 须为 {sorted(LLM_DIAGRAM_TYPES)} 之一，当前: {diagram_type!r}"
        )
    p = Path(path).expanduser().resolve()
    if p.suffix.lower() != ".mdj":
        raise ValueError(f"需要 .mdj 文件，当前: {p}")
    if not p.is_file():
        raise FileNotFoundError(p)

    diagrams = parse_mdj_file(p)
    result = compact_diagrams(diagrams)
    # print(result)
    if diagram_type:
        result = [d for d in result if d.get("diagram_type") == diagram_type]
    return result


def _main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Parse StarUML .mdj → compact LLM JSON")
    ap.add_argument("mdj_path", help="Path to .mdj file")
    ap.add_argument("-o", "--output", help="Write JSON to file (default: stdout)  use_case/sequene/class ")
    ap.add_argument(
        "-t",
        "--type",
        dest="diagram_type",
        choices=sorted(LLM_DIAGRAM_TYPES),
        help="只导出指定类型；输出单张图对象（非数组），取文件中该类型第一张",
    )
    args = ap.parse_args()

    ###################### 入口函数 ########################
    result = parse_mdj(args.mdj_path, args.diagram_type) # 返回值是字典
    #######################################################

    if args.diagram_type:
        if not result:
            print(
                f"错误：文件中未找到类型为 {args.diagram_type!r} 的图",
                file=sys.stderr,
            )
            raise SystemExit(1)
        payload: Any = result[0]
    else:
        payload = result

    out_text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(out_text, encoding="utf-8")
        print(f"Wrote {args.output}")
    else:
        print(out_text)


if __name__ == "__main__":
    _main()