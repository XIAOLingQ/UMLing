from pathlib import Path

from score_runner import ScoreJobConfig, run_job

metric_path = Path(r"E:\UMLing\basemodel\temp_metric\class.json")
output_format_path = Path(r"E:\UMLing\basemodel\output\class.json")
input_uml_path = Path(r"E:\UMLing\basemodel\true_set\total-class-low.json")
calculate_path = Path(r"E:\UMLing\basemodel\true_set\total-class-low.json")
output_path = Path(r"E:\UMLing\basemodel\deepseek\output\class.json")
# 续跑实验快照；None = 不读快照，但仍会从 output_path（class.json）断点续跑
resume_snapshot_path = None
# 要从黄彬菊重新开跑：删掉或改名 class.json，并设 resume_snapshot_path = None

requirement = """题目背景：“萝卜快跑”面向高校师生推出校园智慧出行服务，覆盖校园及周边商圈。
用户端：师生通过APP认证，可预约车辆、实时查看行程、自动结算，并可评分反馈。
调度端：智能调度中心匹配车辆与路线；调度人员监控状态、处理异常。
车辆端：自动驾驶车辆执行接送、返航、充电，并上报状态。

（1）请以师生用户、调度人员、自动驾驶车辆为主要参与者，结合服务核心流程，绘制该服务的用例图。需明确标注参与者、用例及参与者与用例之间的关联关系，同时区分核心业务用例与辅助管理用例。
（2）绘制该服务的类图，需明确核心类（如用户类、车辆类、行程订单类、调度中心类等）、类的属性与方法，以及类之间的关联、依赖、泛化等关系。
（3）绘制用户从发起行程预约到行程完成并结算的完整流程对应的时序图，需明确参与交互的对象、对象之间的消息传递顺序及关键交互节点。
（4）梳理并描述校园自动驾驶出行完整服务流程（从用户发起预约到行程完成、反馈评价），并绘制泳道图，要求：泳道划分清晰，每个活动归属到对应参与方，且至少包含师生用户、平台智能调度中心、自动驾驶车辆等三个泳道。
"""

prompt = [
    {"role": "system", "content": "你是一个专业的UML建模专家，请你根据评分指标对学生的建模作业进行打分"}
]


def main() -> None:
    cfg = ScoreJobConfig(
        name="class",
        diagram_type="class",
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