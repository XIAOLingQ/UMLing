from pathlib import Path

from score_runner import ScoreJobConfig, run_job

metric_path = Path(r"E:\UMLing\basemodel\temp_metric\sequence.json")
output_format_path = Path(r"E:\UMLing\basemodel\output\sequence.json")
input_uml_path = Path(r"E:\UMLing\basemodel\true_set\total-sequence-low.json")
calculate_path = Path(r"E:\UMLing\basemodel\true_set\total-sequence-low.json")
output_path = Path(r"E:\UMLing\basemodel\deepseek\output\sequence.json")
# 续跑：指向已有实验快照；新开实验设为 None
resume_snapshot_path = None

requirement = """题目背景：“萝卜快跑”面向高校师生推出校园智慧出行服务，覆盖校园及周边商圈。
用户端：师生通过APP认证，可预约车辆、实时查看行程、自动结算，并可评分反馈。
调度端：智能调度中心匹配车辆与路线；调度人员监控状态、处理异常。
车辆端：自动驾驶车辆执行接送、返航、充电，并上报状态。

（3）绘制用户从发起行程预约到行程完成并结算的完整流程对应的时序图，需明确参与交互的对象、对象之间的消息传递顺序及关键交互节点。
"""

prompt = [
    {"role": "system", "content": "你是一个专业的UML建模专家，请你根据评分指标对学生的建模作业进行打分"}
]


def main() -> None:
    cfg = ScoreJobConfig(
        name="sequence",
        diagram_type="sequence",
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