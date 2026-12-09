from pathlib import Path

from config import OUT, REQUIREMENT_CLASS, SYSTEM_PROMPT
from runner import ScoreJobConfig, run_job

BASE = Path(__file__).resolve().parents[1] / "basemodel"


def main() -> None:
    run_job(
        ScoreJobConfig(
            name="class",
            diagram_type="class",
            metric_path=BASE / "temp_metric" / "class.json",
            output_format_path=BASE / "output" / "class.json",
            input_uml_path=BASE / "true_set" / "total-class-low.json",
            calculate_path=BASE / "true_set" / "total-class-low.json",
            output_path=OUT / "class.json",
            system_prompt=SYSTEM_PROMPT,
            requirement=REQUIREMENT_CLASS,
        )
    )


if __name__ == "__main__":
    main()