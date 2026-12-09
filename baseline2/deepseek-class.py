from pathlib import Path

from config import OUT, REQUIREMENT_CLASS, SYSTEM_PROMPT
from runner import ScoreJobConfig, run_job

UMLING = Path(__file__).resolve().parents[1]
BASE = UMLING / "basemodel"

metric_path = BASE / "temp_metric" / "class.json"
output_format_path = BASE / "output" / "class.json"
input_uml_path = BASE / "true_set" / "total-class-low.json"
calculate_path = BASE / "true_set" / "total-class-low.json"
output_path = OUT / "class.json"
resume_snapshot_path = None


def main() -> None:
    cfg = ScoreJobConfig(
        name="class",
        diagram_type="class",
        metric_path=metric_path,
        output_format_path=output_format_path,
        input_uml_path=input_uml_path,
        calculate_path=calculate_path,
        output_path=output_path,
        system_prompt=SYSTEM_PROMPT,
        requirement=REQUIREMENT_CLASS,
        resume_snapshot_path=resume_snapshot_path,
    )
    run_job(cfg)


if __name__ == "__main__":
    main()