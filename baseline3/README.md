# Baseline 3

| 文件 | 作用 |
|------|------|
| `pipeline.py` | 独立初评 → **逐一级块**中位数 + issues≥2/3 → 块级汇总 Agent → **合并** |
| `summary_agent.py` | 按投票通过的错误写评语 |
| `runner.py` / `deepseek-*.py` | 实验入口 |

无辩论；与 B2/B4/B5 相同，按一级块产出再合并整图。


从不协商，全图/全块直接中位数 + issue 票。