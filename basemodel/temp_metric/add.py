import json
import re

# 读入 JSON（把你的内容放进 input.json，或直接替换下面字符串）
with open("usecase.json", "r", encoding="utf-8") as f:
    data = json.load(f)

# 匹配二级指标键名，如 CC1.1、CC2.4
pattern = re.compile(r"^UC\d+\.\d+$")

def add_totalscore(obj):
    if isinstance(obj, dict):
        for key, value in obj.items():
            if pattern.match(key) and isinstance(value, dict):
                value["totalscore"] = 10
            add_totalscore(value)

add_totalscore(data)

with open("usecase.json", "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=4)
