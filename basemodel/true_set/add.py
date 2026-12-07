import json
import os


name = "A"  # 这里换成你实际的分类名，或从循环/输入获取


########################################################
# 目录统一放变量，避免重复写反斜杠
base_dir = r"E:\UMLing\basemodel\true_set"
input_file  = os.path.join(base_dir, f"{name}-class.json")

# 1. 读取
with open(input_file, "r", encoding="utf-8") as f:
    data = json.load(f)

# 2. 遍历列表，为每个 {} 添加字段
for item in data:
    item["path"] = "./uml/"+name+"/class/"+item["name"]+".mdj"  

# 3. 写回文件（indent=2 保证格式化，ensure_ascii=False 保留中文）
with open(name+"-class.json", "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
########################################################

########################################################
# 目录统一放变量，避免重复写反斜杠
base_dir = r"E:\UMLing\basemodel\true_set"
input_file  = os.path.join(base_dir, f"{name}-sequence.json")

# 1. 读取
with open(input_file, "r", encoding="utf-8") as f:
    data = json.load(f)

# 2. 遍历列表，为每个 {} 添加字段
for item in data:
    item["path"] = "./uml/"+name+"/sequence/"+item["name"] + ".mdj"  


# 3. 写回文件（indent=2 保证格式化，ensure_ascii=False 保留中文）
with open(name+"-sequence.json", "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
########################################################


########################################################
# 目录统一放变量，避免重复写反斜杠
base_dir = r"E:\UMLing\basemodel\true_set"
input_file  = os.path.join(base_dir, f"{name}-usecase.json")

# 1. 读取
with open(input_file, "r", encoding="utf-8") as f:
    data = json.load(f)

# 2. 遍历列表，为每个 {} 添加字段
for item in data:
    item["path"] = "./uml/"+name+"/usecase/"+item["name"] + ".mdj"  

# 3. 写回文件（indent=2 保证格式化，ensure_ascii=False 保留中文）
with open(name+"-usecase.json", "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
########################################################