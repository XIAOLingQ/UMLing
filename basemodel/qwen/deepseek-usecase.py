from pathlib import Path

from score_runner import ScoreJobConfig, run_job

metric_path = Path(r"E:\UMLing\basemodel\temp_metric\usecase.json")
output_format_path = Path(r"E:\UMLing\basemodel\output\usecase.json")
input_uml_path = Path(r"E:\UMLing\basemodel\true_set\total-usecase-low.json")
calculate_path = Path(r"E:\UMLing\basemodel\true_set\total-usecase-low.json")
output_path = Path(r"E:\UMLing\basemodel\deepseek\output\usecase.json")
# 续跑：指向已有实验快照；新开实验设为 None
resume_snapshot_path = None

requirement = """题目背景：“萝卜快跑”面向高校师生推出校园智慧出行服务，覆盖校园及周边商圈。
用户端：师生通过APP认证，可预约车辆、实时查看行程、自动结算，并可评分反馈。
调度端：智能调度中心匹配车辆与路线；调度人员监控状态、处理异常。
车辆端：自动驾驶车辆执行接送、返航、充电，并上报状态。

（1）请以师生用户、调度人员、自动驾驶车辆为主要参与者，结合服务核心流程，绘制该服务的用例图。需明确标注参与者、用例及参与者与用例之间的关联关系，同时区分核心业务用例与辅助管理用例。
"""

prompt = [
    {"role": "system", "content": "你是一个专业的UML建模专家，请你根据评分指标对学生的建模作业进行打分"}
]


def main() -> None:
    cfg = ScoreJobConfig(
        name="usecase",
        diagram_type="use_case",
        metric_path=metric_path,
        output_format_path=output_format_path,
        input_uml_path=input_uml_path,
        calculate_path=calculate_path,
        output_path=output_path,
        system_prompt=prompt[0]["content"],
        requirement=requirement,
        resume_snapshot_path=resume_snapshot_path,
    )
    run_job(cfg)


if __name__ == "__main__":
    main()