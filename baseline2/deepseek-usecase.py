from pathlib import Path

from config import OUT, REQUIREMENT_USECASE, SYSTEM_PROMPT
from runner import ScoreJobConfig, run_job

UMLING = Path(__file__).resolve().parents[1]
BASE = UMLING / "basemodel"

metric_path = BASE / "temp_metric" / "usecase.json"
output_format_path = BASE / "output" / "usecase.json"
input_uml_path = BASE / "true_set" / "total-usecase-low.json"
calculate_path = BASE / "true_set" / "total-usecase-low.json"
output_path = OUT / "usecase.json"
resume_snapshot_path = None


def main() -> None:
    cfg = ScoreJobConfig(
        name="usecase",
        diagram_type="use_case",
        metric_path=metric_path,
        output_format_path=output_format_path,
        input_uml_path=input_uml_path,
        calculate_path=calculate_path,
        output_path=output_path,
        system_prompt=SYSTEM_PROMPT,
        requirement=REQUIREMENT_USECASE,
        resume_snapshot_path=resume_snapshot_path,
    )
    run_job(cfg)


if __name__ == "__main__":
    main()