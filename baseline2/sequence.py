from pathlib import Path

from config import OUT, REQUIREMENT_SEQUENCE, SYSTEM_PROMPT
from runner import ScoreJobConfig, run_job

UMLING = Path(__file__).resolve().parents[1]
BASE = UMLING / "basemodel"

metric_path = BASE / "temp_metric" / "sequence.json"
output_format_path = BASE / "output" / "sequence.json"
input_uml_path = BASE / "true_set" / "total-sequence-low.json"
calculate_path = BASE / "true_set" / "total-sequence-low.json"
output_path = OUT / "sequence.json"
resume_snapshot_path = None


def main() -> None:
    cfg = ScoreJobConfig(
        name="sequence",
        diagram_type="sequence",
        metric_path=metric_path,
        output_format_path=output_format_path,
        input_uml_path=input_uml_path,
        calculate_path=calculate_path,
        output_path=output_path,
        system_prompt=SYSTEM_PROMPT,
        requirement=REQUIREMENT_SEQUENCE,
        resume_snapshot_path=resume_snapshot_path,
    )
    run_job(cfg)


if __name__ == "__main__":
    main()