import json

# 1. 读取 JSON 文件
with open(r"E:\UMLing\basemodel\true_set\A-class.json", "r", encoding="utf-8") as f:
    data = json.load(f)   # 解析成 list，每个元素是 dict

# 2. 遍历列表，为每个 {} 添加字段
for item in data:
    item["path"] = "./uml/A/class/"+item["name"]     # 方式一：固定值
    # 也可以根据已有字段计算，例如：
    # item["sum"] = item["a"] + item["b"]

# 3. 写回文件（indent=2 保证格式化，ensure_ascii=False 保留中文）
with open("data.json", "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
