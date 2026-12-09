import runpy
from pathlib import Path

if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    for script in ("deepseek-class.py", "deepseek-sequence.py", "deepseek-usecase.py"):
        print(f"===== {script} =====", flush=True)
        runpy.run_path(str(here / script), run_name="__main__")