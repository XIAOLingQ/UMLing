from pathlib import Path

from config import OUT, REQUIREMENT_SEQUENCE, SYSTEM_PROMPT
from runner import ScoreJobConfig, run_job

BASE = Path(__file__).resolve().parents[1] / "basemodel"


def main() -> None:
    run_job(
        ScoreJobConfig(
            name="sequence",
            diagram_type="sequence",
            metric_path=BASE / "temp_metric" / "sequence.json",
            output_format_path=BASE / "output" / "sequence.json",
            input_uml_path=BASE / "true_set" / "total-sequence-low.json",
            calculate_path=BASE / "true_set" / "total-sequence-low.json",
            output_path=OUT / "sequence.json",
            system_prompt=SYSTEM_PROMPT,
            requirement=REQUIREMENT_SEQUENCE,
        )
    )


if __name__ == "__main__":
    main()