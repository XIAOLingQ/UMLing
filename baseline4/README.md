# Baseline 4

| 文件 | 作用 |
|------|------|
| `debate.py` | **按一级指标块**多轮辩论 + **块级 Judge** |
| `pipeline.py` | 三 Agent 按块初评（共用）→ 逐块辩论/Judge → **合并**完整 metric |
| `runner.py` / `deepseek-*.py` | 实验入口 |

流程：对每个 `CC1`、`CC2`… 分别完成辩论与裁决，全部块结束后写入一份最终 JSON（非一次整图辩论）。