from typing_extensions import Required
from util import *
from pathlib import Path

metric_path = Path(r"E:\UMLing\basemodel\temp_metric\class.json")

output_format_path = Path(r"E:\UMLing\basemodel\output\class.json")

input_uml_path = Path(r"E:\UMLing\basemodel\true_set\total-class-low.json") # 中的path字段

requirement = ""

########根据真集字段输出计算指标
calculate_path = Path(r"E:\UMLing\basemodel\true_set\total-class-low.json") # 相应字段
########
prompt = [
    {"role": "system", "content": "你是一个专业的UML建模专家，请你根据评分指标对学生的建模作业进行打分"}
]

input = ""