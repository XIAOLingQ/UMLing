from pathlib import Path

from config import OUT, REQUIREMENT_USECASE, SYSTEM_PROMPT
from runner import ScoreJobConfig, run_job

BASE = Path(__file__).resolve().parents[1] / "basemodel"


def main() -> None:
    run_job(
        ScoreJobConfig(
            name="usecase",
            diagram_type="use_case",
            metric_path=BASE / "temp_metric" / "usecase.json",
            output_format_path=BASE / "output" / "usecase.json",
            input_uml_path=BASE / "true_set" / "total-usecase-low.json",
            calculate_path=BASE / "true_set" / "total-usecase-low.json",
            output_path=OUT / "usecase.json",
            system_prompt=SYSTEM_PROMPT,
            requirement=REQUIREMENT_USECASE,
        )
    )


if __name__ == "__main__":
    main()