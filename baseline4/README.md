# Baseline 4

| 文件 | 作用 |
|------|------|
| `debate.py` | 多轮辩论修订 + Judge |
| `pipeline.py` | 3 Agent 初评 → 无条件辩论 → Judge 终裁 |
| `runner.py` / `deepseek-*.py` | 实验入口 |


固定轮次辩论 + 法官裁决，无共识早停。