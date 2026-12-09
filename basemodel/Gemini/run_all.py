"""依次运行类图 / 时序图 / 用例图评分（支持断点续跑）。"""

from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_main(script_name: str):
    path = Path(__file__).with_name(script_name)
    spec = importlib.util.spec_from_file_location(script_name.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod.main


def main() -> None:
    for script in ("deepseek-class.py", "deepseek-sequence.py", "deepseek-usecase.py"):
        print(f"===== {script} =====", flush=True)
        _load_main(script)()


if __name__ == "__main__":
    main()